from __future__ import annotations
import json
from copy import deepcopy
from .database import Database
from .domain import utc_now

DEFAULT_CONFIG={
 "schema_version":2,
 "game":{"adapter":"mock","tick_ms":400,"host":"127.0.0.1","port":4765,"target_status":"awaiting_game","policy":"simulation","calibration":{}},
 "stream":{"provider":"mock","channel":"simulator","host":"127.0.0.1","port":4455,"secret_key":"obs_password","start_stream":False,"scene_name":"LiveLoop - Ao Vivo"},
 "avatar":{"enabled":True,"preview_path":"{APP_ROOT}/assets/avatar/liveloop-human-balaclava-preview.png","manifest_path":"{APP_ROOT}/assets/avatar/avatar_manifest.json"},
 "bot":{"enabled":True,"interval_ms":900},
 "gifts":{"Rose":{"action":"boost","cooldown_ms":1200,"priority":20},"TikTok":{"action":"jump","cooldown_ms":500,"priority":30},"Lion":{"action":"shield","cooldown_ms":4000,"priority":40}},
 "overlay":{"enabled":True},"watchdog":{"interval_ms":1500}
}

class ProfileManager:
    def __init__(self, db: Database): self.db=db
    def ensure_default(self):
        rows=self.db.query("SELECT id FROM profiles ORDER BY id LIMIT 1")
        if rows: return rows[0]["id"]
        now=utc_now(); return self.db.execute("INSERT INTO profiles(name,config_json,created_at,updated_at) VALUES(?,?,?,?)",("Perfil local",json.dumps(DEFAULT_CONFIG),now,now))
    def list(self): return self.db.query("SELECT id,name,config_json,updated_at FROM profiles ORDER BY name")
    def create(self,name:str,config:dict|None=None):
        name=name.strip()
        if not name:raise ValueError("Nome do perfil obrigatório")
        config=deepcopy(config or DEFAULT_CONFIG);self.validate(config);now=utc_now()
        try:profile_id=self.db.execute("INSERT INTO profiles(name,config_json,created_at,updated_at) VALUES(?,?,?,?)",(name,json.dumps(config),now,now))
        except Exception as exc:raise ValueError("Já existe um perfil com esse nome") from exc
        self.db.audit("profile","created",{"profile_id":profile_id});return profile_id
    def delete(self,profile_id:int):
        if len(self.list())<=1:raise ValueError("O último perfil não pode ser excluído")
        self.db.execute("DELETE FROM profiles WHERE id=?",(profile_id,));self.db.audit("profile","deleted",{"profile_id":profile_id})
    def load(self, profile_id: int):
        rows=self.db.query("SELECT * FROM profiles WHERE id=?",(profile_id,))
        if not rows: raise KeyError(profile_id)
        row=rows[0]; row["config"]=json.loads(row.pop("config_json")); return row
    def save(self, profile_id: int, name: str, config: dict):
        self.validate(config)
        self.db.execute("UPDATE profiles SET name=?,config_json=?,updated_at=? WHERE id=?",(name,json.dumps(config),utc_now(),profile_id)); self.db.audit("profile","updated",{"profile_id":profile_id})
    @staticmethod
    def validate(config: dict):
        required=("schema_version","game","stream","avatar","bot","gifts","overlay","watchdog")
        missing=[k for k in required if k not in config]
        if missing: raise ValueError("Configuração incompleta: "+", ".join(missing))
        if not isinstance(config["gifts"],dict) or not config["gifts"]:raise ValueError("Configure ao menos um Gift")
        for name,rule in config["gifts"].items():
            if not name or not isinstance(rule,dict) or not rule.get("action"):raise ValueError(f"Mapeamento inválido: {name or '<sem nome>'}")
            cooldown=rule.get("cooldown_ms",0);priority=rule.get("priority",20)
            if not isinstance(cooldown,int) or cooldown<0:raise ValueError(f"Cooldown inválido: {name}")
            if priority not in (10,20,30,40):raise ValueError(f"Prioridade inválida: {name}")
        for section,key in (("bot","interval_ms"),("watchdog","interval_ms")):
            if not isinstance(config[section].get(key),int) or config[section][key]<20:raise ValueError(f"Intervalo inválido: {section}.{key}")
    def clone_default(self): return deepcopy(DEFAULT_CONFIG)
    @staticmethod
    def upgrade(config:dict):
        """Migrate 0.3 profiles without pretending the bundled fixture is a target game."""
        upgraded=deepcopy(config);changed=False
        if upgraded.get("schema_version",1)<2:
            upgraded["schema_version"]=2;changed=True
        game=upgraded.setdefault("game",deepcopy(DEFAULT_CONFIG["game"]))
        process=game.get("process") or {};legacy_path=" ".join(str(value) for value in (process.get("executable",""),process.get("cwd",""),*(process.get("args") or [])))
        if game.get("adapter")=="bridge" and "liveloop-platformer" in legacy_path:
            upgraded["game"]=deepcopy(DEFAULT_CONFIG["game"]);changed=True
        else:
            for key,value in DEFAULT_CONFIG["game"].items():
                if key not in game:game[key]=deepcopy(value);changed=True
        avatar=upgraded.setdefault("avatar",{})
        if "human-balaclava" not in str(avatar.get("preview_path","")):
            upgraded["avatar"]=deepcopy(DEFAULT_CONFIG["avatar"]);changed=True
        for section in ("stream","bot","gifts","overlay","watchdog"):
            if section not in upgraded:upgraded[section]=deepcopy(DEFAULT_CONFIG[section]);changed=True
        return upgraded,changed
    @staticmethod
    def studio_without_game_config(root=None):
        from pathlib import Path
        base=Path(root) if root else None
        def target(relative):
            return str(base/relative) if base else "{APP_ROOT}/"+relative.as_posix()
        config=deepcopy(DEFAULT_CONFIG)
        config["game"].update({"adapter":"mock","target_status":"awaiting_game","policy":"simulation","candidate":"At Light Speed","calibration":{}})
        config["stream"].update({"provider":"obs","start_stream":False,"process":{"enabled":True,"executable":target(Path("work/portable/obs/bin/64bit/obs64.exe")),"args":["--portable","--minimize-to-tray"],"cwd":target(Path("work/portable/obs/bin/64bit")),"hidden":False,"websocket_config":target(Path("work/portable/obs/config/obs-studio/plugin_config/obs-websocket/config.json"))}})
        config["avatar"]={"enabled":True,"preview_path":target(Path("assets/avatar/liveloop-human-balaclava-preview.png")),"manifest_path":target(Path("assets/avatar/avatar_manifest.json"))}
        config["bot"]["interval_ms"]=700
        return config

    @staticmethod
    def local_studio_config(root=None):
        """Compatibility alias: the public studio no longer bundles a demo game."""
        return ProfileManager.studio_without_game_config(root)

    @staticmethod
    def snake_arena_config(root=None):
        """Owned LiveLoop arena controlled directly through the local bridge."""
        from pathlib import Path
        base=Path(root) if root else None
        def target(relative):
            return str(base/relative) if base else "{APP_ROOT}/"+relative.as_posix()
        config=deepcopy(DEFAULT_CONFIG)
        config["game"].update({
            "adapter":"bridge",
            "host":"127.0.0.1",
            "port":4765,
            "target_status":"owned_game",
            "policy":"direct_owned_bridge",
            "candidate":"LiveLoop Snake Arena",
            "process":{
                "enabled":True,
                "executable":target(Path("work/godot-4.7.2/Godot_v4.7.2-stable_win64.exe")),
                "args":["--path",target(Path("game/liveloop-snake-arena"))],
                "cwd":target(Path("game/liveloop-snake-arena")),
                "hidden":False,
            },
        })
        config["stream"]={"provider":"mock","channel":"simulator","host":"127.0.0.1","port":4455,"secret_key":"obs_password","start_stream":False,"scene_name":"LiveLoop - Ao Vivo"}
        # The avatar is not rendered in this game, but its validated assets stay
        # available to the independent overlay/event pipeline.
        config["avatar"]["enabled"]=False
        config["bot"]["interval_ms"]=850
        config["gifts"]={
            "Rose":{"action":"gift_apple","cooldown_ms":350,"priority":20},
            "Heart Me":{"action":"gift_apples_10","cooldown_ms":700,"priority":30},
            "Doughnut":{"action":"gift_apples_30","cooldown_ms":1200,"priority":40},
        }
        return config

    @staticmethod
    def development_lab_config(root=None):
        """Internal MIT fixture used by developers; never presented as the target game."""
        from pathlib import Path
        base=Path(root) if root else Path(__file__).resolve().parents[1]
        config=ProfileManager.studio_without_game_config(base)
        config["game"].update({"adapter":"bridge","target_status":"internal_fixture","process":{"enabled":True,"executable":str(base/"work/portable/godot/Godot_v4.6.3-stable_win64.exe"),"args":["--path",str(base/"game/liveloop-platformer")],"cwd":str(base/"game/liveloop-platformer"),"hidden":False}})
        return config

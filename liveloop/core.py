from __future__ import annotations
import logging, secrets, threading, time
from pathlib import Path
from .adapters import MockGameAdapter, MockStreamController, SimulatorEventSource
from .avatar import AvatarEngine
from .config import ProfileManager
from .database import Database
from .domain import GiftEvent, SessionState, utc_now
from .engines import BotEngine, GiftEngine, Watchdog
from .security import SecretStore
from .integrations.obs import ObsWebSocketController, provision_obs_websocket_config, provision_portable_obs_user_config, recover_portable_obs_sentinels
from .integrations.game_bridge import JsonLineGameAdapter
from .integrations.process import application_root, build_managed_process
from .game_automation import CalibratedInputGameAdapter, GameCalibration
from .overlay import OverlayEngine
from .snake_robot import SnakeGift, SnakeRobot

ALLOWED={
 SessionState.DRAFT:{SessionState.PREFLIGHT}, SessionState.PREFLIGHT:{SessionState.READY,SessionState.FAILED},
 SessionState.READY:{SessionState.STARTING,SessionState.DRAFT}, SessionState.STARTING:{SessionState.LIVE,SessionState.FAILED},
 SessionState.LIVE:{SessionState.DEGRADED,SessionState.PAUSED,SessionState.STOPPING}, SessionState.DEGRADED:{SessionState.LIVE,SessionState.PAUSED,SessionState.STOPPING,SessionState.FAILED},
 SessionState.PAUSED:{SessionState.LIVE,SessionState.STOPPING}, SessionState.STOPPING:{SessionState.COMPLETED,SessionState.FAILED},
 SessionState.COMPLETED:{SessionState.DRAFT}, SessionState.FAILED:{SessionState.DRAFT}
}

class LiveLoopCore:
    def __init__(self,data_dir:Path):
        data_dir.mkdir(parents=True,exist_ok=True); self.data_dir=data_dir; self.db=Database(data_dir/"liveloop.db"); self.db.recover_interrupted_sessions();self.profiles=ProfileManager(self.db); self.secrets=SecretStore(data_dir/"secrets")
        default_id=self.profiles.ensure_default();requested=self.db.get_setting("active_profile_id",default_id)
        try:
            profile=self.profiles.load(int(requested));self.config,self._config_migrated=self.profiles.upgrade(profile["config"]);self.profile_id=int(requested)
            if self._config_migrated:self.profiles.save(self.profile_id,profile["name"],self.config);self.db.audit("configuration","migrated_to_v2",{"profile_id":self.profile_id})
        except (KeyError,ValueError,TypeError):self.profile_id=default_id;self.config=self.profiles.load(default_id)["config"]
        self.state=SessionState.DRAFT; self.session_id=None; self.listeners=[]; self._lock=threading.RLock();self._configure_modules()
    def _configure_modules(self):
        self.game_process=None;self.stream_process=None;self.game=self._build_game();self.stream=self._build_stream();self.events=SimulatorEventSource()
        self._snake_seed=secrets.randbits(63);self.snake=SnakeRobot(seed=self._snake_seed)
        avatar_cfg=self.config.get("avatar",{});manifest=self._resolve_app_path(avatar_cfg.get("manifest_path")) if avatar_cfg.get("manifest_path") else None
        self.avatar=AvatarEngine(manifest,self._avatar_changed);self.overlay=OverlayEngine(self.avatar.asset_dir)
        self.gifts=GiftEngine(self.config["gifts"],self.game,self._gift_result);self.bot=BotEngine(self.game,self.config["bot"]["interval_ms"],self._bot_action)
        self.watchdog=Watchdog({"game":self.game.health,"stream":self.stream.health},self._health,self.config["watchdog"]["interval_ms"],{"game":self._recover_game,"stream":self._recover_stream});self.events.subscribe(self.gifts.accept)
    @staticmethod
    def _resolve_app_path(value):
        if not value:return None
        root=application_root();resolved=Path(str(value).replace("{APP_ROOT}",str(root)))
        return resolved if resolved.is_absolute() else root/resolved
    def _build_stream(self):
        cfg=self.config["stream"]
        if cfg.get("provider")=="obs":
            secret_key=cfg.get("secret_key","obs_password");password=self.secrets.get(secret_key)
            if not password:password=secrets.token_urlsafe(24);self.secrets.set(secret_key,password);self.db.audit("security","obs_secret_created")
            process_cfg=cfg.get("process");extra=[]
            if process_cfg:
                config_path=process_cfg.get("websocket_config")
                if config_path:
                    root=application_root();resolved=Path(str(config_path).replace("{APP_ROOT}",str(root)));resolved=resolved if resolved.is_absolute() else root/resolved
                    removed=recover_portable_obs_sentinels(resolved)
                    if removed:self.db.audit("watchdog","obs_stale_sentinels_removed",{"count":removed})
                    provision_portable_obs_user_config(resolved)
                    provision_obs_websocket_config(resolved,password,int(cfg.get("port",4455)))
                # The password is provisioned in OBS' own configuration. Never expose
                # it in the process command line, where other local processes can read it.
                extra=[f"--websocket_port={int(cfg.get('port',4455))}","--websocket_ipv4_only"]
                self.stream_process=build_managed_process("obs",process_cfg,extra)
            return ObsWebSocketController(cfg.get("host","127.0.0.1"),int(cfg.get("port",4455)),password,cfg.get("start_stream",False),cfg.get("scene_name"))
        return MockStreamController()
    def _build_game(self):
        cfg=self.config["game"]
        if cfg.get("adapter")=="bridge":
            self.game_process=build_managed_process("game",cfg.get("process"));return JsonLineGameAdapter(cfg.get("host","127.0.0.1"),cfg.get("port",4765))
        if cfg.get("adapter")=="calibrated":return CalibratedInputGameAdapter(GameCalibration.from_dict(cfg.get("calibration")))
        return MockGameAdapter()
    def _start_external_processes(self):
        if self.game_process:self.game_process.start()
        if self.stream_process:self.stream_process.start()
    def open_game(self):
        """Open the configured local game without starting a LiveLoop session."""
        if not self.game_process:raise RuntimeError("Este perfil não possui um jogo local configurado")
        process=self.game_process.start()
        self.db.audit("game","window_opened",{"pid":process.pid if process else None})
        return process.pid if process else None
    @staticmethod
    def _connect_with_retry(component,timeout=25):
        deadline=time.monotonic()+timeout;last_error=None
        while time.monotonic()<deadline:
            try:component.connect();return
            except Exception as exc:last_error=exc;time.sleep(.25)
        raise RuntimeError(f"Tempo esgotado aguardando {type(component).__name__}: {last_error}") from last_error
    def _stop_external_processes(self):
        if self.stream_process:self.stream_process.stop()
        if self.game_process:self.game_process.stop()
    def subscribe(self,callback):self.listeners.append(callback)
    def activate_profile(self,profile_id:int):
        if self.state not in (SessionState.DRAFT,SessionState.COMPLETED,SessionState.FAILED):raise RuntimeError("Encerre a sessão antes de trocar o perfil")
        self._shutdown_modules();profile=self.profiles.load(profile_id);self.profile_id=profile_id;self.config=profile["config"];self.db.set_setting("active_profile_id",profile_id);self.db.audit("profile","activated",{"profile_id":profile_id})
        self.state=SessionState.DRAFT;self.session_id=None;self._configure_modules();self._notify("state",self.state.value)
    def _notify(self,kind,payload):
        for listener in tuple(self.listeners):
            try:listener(kind,payload)
            except Exception:logging.exception("listener failed")
    def transition(self,target:SessionState):
        with self._lock:
            if target not in ALLOWED.get(self.state,set()):raise ValueError(f"Transição inválida: {self.state.value} → {target.value}")
            previous=self.state;self.state=target
            if self.session_id:self.db.execute("UPDATE sessions SET state=? WHERE id=?",(target.value,self.session_id))
            self.db.audit("session","state_changed",{"from":previous.value,"to":target.value});self._notify("state",target.value)
    def preflight(self):
        self.transition(SessionState.PREFLIGHT);checks=[]
        try:self._start_external_processes()
        except Exception as exc:checks.append(("Processos externos",False,str(exc)))
        try:
            integrity=self.db.query("PRAGMA quick_check")[0]["quick_check"];checks.append(("Banco local",integrity=="ok",integrity))
        except Exception as exc:checks.append(("Banco local",False,str(exc)))
        try:self.profiles.validate(self.config);checks.append(("Configuração",True,"Perfil válido"))
        except Exception as exc:checks.append(("Configuração",False,str(exc)))
        avatar_status=self.avatar.health();checks.append(("Avatar",avatar_status.healthy,avatar_status.message))
        try:self._connect_with_retry(self.game);status=self.game.health();self.game.disconnect();checks.append(("Adaptador de jogo",status.healthy,type(self.game).__name__))
        except Exception as exc:checks.append(("Adaptador de jogo",False,str(exc)))
        if hasattr(self.stream,"connect"):
            try:self._connect_with_retry(self.stream);self.stream.disconnect();checks.append(("OBS",True,"Conexão e autenticação válidas"))
            except Exception as exc:checks.append(("OBS",False,str(exc)))
        else:checks.append(("Transmissão",True,"Simulador local"))
        checks.append(("Fonte de eventos",True,type(self.events).__name__))
        if all(x[1] for x in checks):self.transition(SessionState.READY)
        else:
            self.transition(SessionState.FAILED)
            self._stop_external_processes()
        return checks
    def start(self):
        if self.state is SessionState.DRAFT:self.preflight()
        self.transition(SessionState.STARTING);self.session_id=self.db.execute("INSERT INTO sessions(profile_id,state,started_at) VALUES(?,?,?)",(self.profile_id,SessionState.STARTING.value,utc_now()))
        try:
            self._start_external_processes()
            self._connect_with_retry(self.game)
            if hasattr(self.game,"start_game"):self.game.start_game()
            if hasattr(self.stream,"connect"):self._connect_with_retry(self.stream)
            self.avatar.start();self.overlay.start()
            if hasattr(self.stream,"prepare_scenes"):
                avatar_path=self.config.get("avatar",{}).get("preview_path");avatar=str(self._resolve_app_path(avatar_path)) if avatar_path else None
                self.stream.prepare_scenes(self.overlay.url,avatar)
            self.stream.start();self.gifts.start();self.bot.start();self.watchdog.start();self.transition(SessionState.LIVE)
        except Exception:
            self._shutdown_modules();self.transition(SessionState.FAILED);raise
    def pause(self):
        if hasattr(self.game,"pause"):self.game.pause()
        self.transition(SessionState.PAUSED);self.bot.stop();self.gifts.pause()
    def resume(self):
        if hasattr(self.game,"resume"):self.game.resume()
        self.gifts.resume();self.bot.start();self.transition(SessionState.LIVE)
    def stop(self):
        if self.state not in (SessionState.LIVE,SessionState.DEGRADED,SessionState.PAUSED):return
        self.transition(SessionState.STOPPING)
        if hasattr(self.game,"stop_game"):
            try:self.game.stop_game()
            except Exception:pass
        self._shutdown_modules();self.transition(SessionState.COMPLETED);self.db.execute("UPDATE sessions SET ended_at=? WHERE id=?",(utc_now(),self.session_id))
    def close(self):
        """Release modules and only the external processes started by this core."""
        if self.state in (SessionState.LIVE,SessionState.DEGRADED,SessionState.PAUSED):
            self.stop()
            return
        self._shutdown_modules()
    def _shutdown_modules(self):
        self.watchdog.stop();self.bot.stop();self.gifts.stop();self.avatar.stop();self.overlay.stop();self.stream.stop()
        if hasattr(self.stream,"disconnect"):self.stream.disconnect()
        self.game.disconnect()
        self._stop_external_processes()
    def _recover_game(self):
        if getattr(self.game,"fail_mode",False):return
        if self.game_process:self.game_process.start()
        self._connect_with_retry(self.game);self.db.audit("watchdog","game_recovered")
    def _recover_stream(self):
        if self.stream_process:self.stream_process.start()
        if hasattr(self.stream,"connect") and not getattr(self.stream,"connected",False):self._connect_with_retry(self.stream)
        self.stream.start();self.db.audit("watchdog","stream_recovered")
    def reset(self):self.transition(SessionState.DRAFT);self.session_id=None
    def simulate(self,gift_name,sender="viewer",quantity=1,event_id=None):
        event=GiftEvent(gift_name,sender,quantity,**({"event_id":event_id} if event_id else {}));self.events.emit(event);return event
    def simulate_snake_gift(self,gift_name,sender="viewer",quantity=1,event_id=None,profile_image_url=""):
        gift=SnakeGift(gift_name,sender,max(1,int(quantity)),**({"event_id":event_id} if event_id else {}),profile_image_url=profile_image_url)
        outcome=self.snake.submit_gift(gift)
        if outcome=="queued":self.snake.process_gifts()
        self.db.audit("snake_simulator","gift_"+outcome,{"event_id":gift.event_id,"gift":gift.gift_name,"sender":gift.sender,"quantity":gift.quantity})
        self._notify("snake_gift",{"gift":gift.gift_name,"sender":gift.sender,"outcome":outcome})
        return gift,outcome
    def tick_snake(self):
        events=self.snake.tick()
        for event in events:
            if event.kind in ("apple_eaten","strategy_changed","board_completed"):
                self._notify("snake",{"kind":event.kind,**event.data})
        return events
    def reset_snake(self):
        previous_route=self.snake.route.cells
        for _ in range(8):
            seed=secrets.randbits(63);candidate=SnakeRobot(seed=seed)
            if candidate.route.cells!=previous_route:break
        else:raise RuntimeError("Não foi possível gerar um novo percurso orgânico")
        self._snake_seed=seed;self.snake=candidate
        self.db.audit("snake_simulator","reset",{"route_turns":self.snake.snapshot()["route_turns"]})
        self._notify("snake",{"kind":"reset","route_turns":self.snake.snapshot()["route_turns"]})
    def _gift_result(self,event,outcome,error=None):
        if outcome!="queued" and self.session_id:self.db.record_gift_result(self.session_id,event,outcome)
        self._notify("gift",{"gift":event.gift_name,"sender":event.sender,"outcome":outcome,"error":error})
        if outcome=="executed":
            rule=self.config.get("gifts",{}).get(event.gift_name,{})
            reaction=rule.get("reaction") or ("gift_high" if rule.get("priority",20)>=30 or event.quantity>=5 else "gift_low")
            state=self.avatar.react(reaction,f"{event.gift_name} de {event.sender}")
            self.overlay.publish(event.gift_name,f"{event.sender} • x{event.quantity}",state.get("image"))
    def _avatar_changed(self,state):
        self._notify("avatar",state)
        if hasattr(self,"overlay") and self.overlay:
            self.overlay.set_avatar(state.get("image",""),state.get("detail",""))
    def _bot_action(self,action,*detail):
        self.db.metric("bot.action",1,{"action":action,"detail":detail})
        if action=="failed":self.avatar.react("damage",str(detail[0]) if detail else "Falha do bot")
        elif action=="restart":self.avatar.react("damage","Reiniciando percurso",1.4)
        elif action in ("run","left","right","jump"):self.avatar.react("focus","Jogando",0.7)
    def preview_avatar_reaction(self,reaction):
        state=self.avatar.react(reaction,"Teste de reação",2.4)
        if not self.overlay.server:self.overlay.start()
        self.overlay.set_avatar(state.get("image",""),state.get("detail",""))
        self.db.audit("avatar","reaction_previewed",{"reaction":reaction})
        return state
    def _health(self,status):
        self._notify("health",status)
        if self.state is SessionState.LIVE and not status.healthy:
            try:self.transition(SessionState.DEGRADED)
            except ValueError:pass
        elif self.state is SessionState.DEGRADED and self.game.health().healthy and self.stream.health().healthy:
            try:self.transition(SessionState.LIVE)
            except ValueError:pass
    def diagnostics(self):
        try:game=self.game.snapshot();game.setdefault("adapter",type(self.game).__name__)
        except Exception as exc:game={"connected":False,"score":0,"adapter":type(self.game).__name__,"message":str(exc)}
        try:stream=self.stream.health()
        except Exception as exc:stream=type("Status",(),{"component":type(self.stream).__name__,"healthy":False,"message":str(exc),"checked_at":utc_now()})()
        robots=[]
        for status in (self.bot.health(),self.gifts.health(),self.watchdog.health(),self.overlay.health(),self.avatar.health()):robots.append({"component":status.component,"healthy":status.healthy,"message":status.message})
        return {"state":self.state.value,"game":game,"game_target_status":self.config.get("game",{}).get("target_status","configured"),"stream":{"component":stream.component,"healthy":stream.healthy,"message":stream.message,"checked_at":stream.checked_at},"avatar":self.avatar.snapshot(),"snake":self.snake.snapshot(),"robots":robots,"queue":self.gifts.queue_size,"database":str(self.db.path)}

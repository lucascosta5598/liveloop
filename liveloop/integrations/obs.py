from __future__ import annotations
import base64, configparser, hashlib, json, re
from pathlib import Path
from uuid import uuid4
from .types import IntegrationError
from .websocket import LocalWebSocket
from ..domain import HealthStatus

def obs_authentication(password: str, salt: str, challenge: str) -> str:
    secret=base64.b64encode(hashlib.sha256((password+salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((secret+challenge).encode()).digest()).decode()

def provision_obs_websocket_config(path:Path,password:str,port=4455):
    """Provision OBS' own local config while DPAPI remains LiveLoop's source of truth."""
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    current={}
    if path.exists():
        try:current=json.loads(path.read_text(encoding="utf-8"))
        except (OSError,json.JSONDecodeError):current={}
    current.update({"alerts_enabled":False,"auth_required":True,"first_load":False,"server_enabled":True,"server_password":password,"server_port":int(port)})
    temporary=path.with_suffix(".tmp");temporary.write_text(json.dumps(current,indent=2),encoding="utf-8");temporary.replace(path)
    return path

def recover_portable_obs_sentinels(websocket_config_path:Path):
    """Remove only stale OBS 32 run markers from LiveLoop's portable config."""
    config_path=Path(websocket_config_path).resolve()
    try:obs_config_root=config_path.parents[2]
    except IndexError:return 0
    sentinel=obs_config_root/".sentinel"
    if not sentinel.is_dir():return 0
    removed=0
    for marker in sentinel.iterdir():
        if marker.is_file() and marker.stat().st_size==0 and re.fullmatch(r"run_[0-9a-fA-F-]{36}",marker.name):
            marker.unlink();removed+=1
    return removed

def provision_portable_obs_user_config(websocket_config_path:Path):
    """Disable OBS first-run modal and allow background tray operation."""
    config_path=Path(websocket_config_path).resolve();user_path=config_path.parents[2]/"user.ini"
    parser=configparser.ConfigParser(interpolation=None);parser.optionxform=str
    if user_path.is_file():parser.read(user_path,encoding="utf-8-sig")
    if not parser.has_section("General"):parser.add_section("General")
    parser.set("General","FirstRun","false")
    parser.set("General","ConfirmOnExit","false")
    if not parser.has_section("BasicWindow"):parser.add_section("BasicWindow")
    parser.set("BasicWindow","SysTrayEnabled","true");parser.set("BasicWindow","SysTrayWhenStarted","true");parser.set("BasicWindow","ConfirmOnExit","false")
    user_path.parent.mkdir(parents=True,exist_ok=True);temporary=user_path.with_suffix(".tmp")
    with temporary.open("w",encoding="utf-8",newline="") as handle:parser.write(handle,space_around_delimiters=False)
    temporary.replace(user_path);return user_path

class ObsProtocol:
    RPC_VERSION=1
    @classmethod
    def identify(cls, hello: dict, password: str|None=None) -> dict:
        data=hello.get("d",{});auth=data.get("authentication");identify={"rpcVersion":cls.RPC_VERSION,"eventSubscriptions":0}
        if auth:
            if not password:raise IntegrationError("OBS exige senha")
            identify["authentication"]=obs_authentication(password,auth["salt"],auth["challenge"])
        return {"op":1,"d":identify}
    @staticmethod
    def request(request_type: str, request_data: dict|None=None, request_id: str|None=None) -> dict:
        if not request_type:raise ValueError("request_type obrigatório")
        return {"op":6,"d":{"requestType":request_type,"requestId":request_id or str(uuid4()),"requestData":request_data or {}}}
    @staticmethod
    def require_success(message: dict) -> dict:
        if message.get("op")!=7:raise IntegrationError("Resposta OBS inesperada")
        status=message.get("d",{}).get("requestStatus",{})
        if not status.get("result"):raise IntegrationError(status.get("comment","OBS rejeitou a solicitação"))
        return message.get("d",{}).get("responseData",{})

class ObsWebSocketController:
    """OBS WebSocket 5.x controller with an idempotent LiveLoop scene setup."""

    LIVE_SCENE="LiveLoop - Ao Vivo"
    STANDBY_SCENE="LiveLoop - Preparacao"
    GAME_INPUT="LiveLoop - Jogo"
    OVERLAY_INPUT="LiveLoop - Overlay"
    STANDBY_INPUT="LiveLoop - Avatar"

    def __init__(self,host="127.0.0.1",port=4455,password: str|None=None,auto_start_stream=True,scene_name=None):
        self.url=f"ws://{host}:{port}";self.password=password;self.ws=None;self.connected=False;self.streaming=False
        self.auto_start_stream=bool(auto_start_stream);self.scene_name=scene_name or self.LIVE_SCENE;self.prepared=False
    def connect(self):
        self.ws=LocalWebSocket(self.url);self.ws.connect();hello=json.loads(self.ws.recv_text())
        if hello.get("op")!=0:raise IntegrationError("OBS não enviou Hello")
        self.ws.send_text(json.dumps(ObsProtocol.identify(hello,self.password)));identified=json.loads(self.ws.recv_text())
        if identified.get("op")!=2:raise IntegrationError("OBS não confirmou identificação")
        self.connected=True
    def request(self,request_type,data=None):
        if not self.connected:raise IntegrationError("OBS desconectado")
        message=ObsProtocol.request(request_type,data);request_id=message["d"]["requestId"];self.ws.send_text(json.dumps(message))
        while True:
            response=json.loads(self.ws.recv_text())
            if response.get("op")==7 and response.get("d",{}).get("requestId")==request_id:return ObsProtocol.require_success(response)
    def _ensure_scene(self,name:str):
        scenes=self.request("GetSceneList").get("scenes",[])
        if not any(scene.get("sceneName")==name for scene in scenes):self.request("CreateScene",{"sceneName":name})
    def _scene_items(self,scene_name:str):return self.request("GetSceneItemList",{"sceneName":scene_name}).get("sceneItems",[])
    def _ensure_input(self,scene_name:str,input_name:str,input_kind:str,settings:dict):
        items=self._scene_items(scene_name)
        existing=next((item for item in items if item.get("sourceName")==input_name),None)
        if existing:
            self.request("SetInputSettings",{"inputName":input_name,"inputSettings":settings,"overlay":True})
            return existing.get("sceneItemId")
        inputs=self.request("GetInputList").get("inputs",[])
        if any(item.get("inputName")==input_name for item in inputs):
            return self.request("CreateSceneItem",{"sceneName":scene_name,"sourceName":input_name,"sceneItemEnabled":True}).get("sceneItemId")
        return self.request("CreateInput",{"sceneName":scene_name,"inputName":input_name,"inputKind":input_kind,"inputSettings":settings,"sceneItemEnabled":True}).get("sceneItemId")
    def prepare_scenes(self,overlay_url:str|None=None,avatar_image:str|None=None):
        self._ensure_scene(self.LIVE_SCENE);self._ensure_scene(self.STANDBY_SCENE)
        game_id=self._ensure_input(self.LIVE_SCENE,self.GAME_INPUT,"game_capture",{"capture_mode":"any_fullscreen","allow_transparency":True})
        if game_id is not None:
            self.request("SetSceneItemTransform",{"sceneName":self.LIVE_SCENE,"sceneItemId":game_id,"sceneItemTransform":{"boundsType":"OBS_BOUNDS_SCALE_INNER","boundsWidth":1080.0,"boundsHeight":1920.0,"positionX":0.0,"positionY":0.0}})
        if overlay_url:
            overlay_id=self._ensure_input(self.LIVE_SCENE,self.OVERLAY_INPUT,"browser_source",{"url":overlay_url,"width":1080,"height":1920,"shutdown":False,"restart_when_active":True})
            if overlay_id is not None:self.request("SetSceneItemTransform",{"sceneName":self.LIVE_SCENE,"sceneItemId":overlay_id,"sceneItemTransform":{"positionX":0.0,"positionY":0.0}})
        if avatar_image:
            avatar_id=self._ensure_input(self.STANDBY_SCENE,self.STANDBY_INPUT,"image_source",{"file":avatar_image,"unload":False})
            if avatar_id is not None:self.request("SetSceneItemTransform",{"sceneName":self.STANDBY_SCENE,"sceneItemId":avatar_id,"sceneItemTransform":{"boundsType":"OBS_BOUNDS_SCALE_INNER","boundsWidth":880.0,"boundsHeight":1480.0,"positionX":100.0,"positionY":120.0}})
        self.request("SetCurrentProgramScene",{"sceneName":self.scene_name});self.prepared=True
        return {"live_scene":self.LIVE_SCENE,"standby_scene":self.STANDBY_SCENE,"prepared":True}
    def start(self):
        self.request("SetCurrentProgramScene",{"sceneName":self.scene_name})
        if self.auto_start_stream:self.request("StartStream");self.streaming=True
    def stop(self):
        if self.connected and self.streaming:
            try:self.request("StopStream")
            finally:self.streaming=False
    def disconnect(self):
        if self.ws:self.ws.close()
        self.connected=False
    def health(self):
        if not self.connected:return HealthStatus("obs-stream",False,"OBS desconectado")
        state="transmitindo" if self.streaming else ("cenas prontas" if self.prepared else "conectado")
        return HealthStatus("obs-stream",True,f"OBS {state}")

from __future__ import annotations
import json, socket, threading
from ..domain import GameCommand, HealthStatus
from ..adapters import GameAdapter
from .types import IntegrationError

class JsonLineGameAdapter(GameAdapter):
    PROTOCOL_VERSION=1
    def __init__(self,host="127.0.0.1",port=4765,timeout=2):
        if host not in ("127.0.0.1","localhost","::1"):raise ValueError("Game Bridge deve ser local")
        self.host=host;self.port=int(port);self.timeout=timeout;self.sock=None;self.file=None;self._lock=threading.RLock();self.game_name="";self.game_version=""
    def connect(self):
        with self._lock:
            self.sock=socket.create_connection((self.host,self.port),self.timeout);self.sock.settimeout(self.timeout);self.file=self.sock.makefile("rwb")
            response=self._call({"type":"hello","protocol":self.PROTOCOL_VERSION,"client":"LiveLoop"})
            if response.get("type")!="hello" or response.get("protocol")!=self.PROTOCOL_VERSION:self.disconnect();raise IntegrationError("Versão incompatível do Game Bridge")
            self.game_name=str(response.get("game","Jogo"));self.game_version=str(response.get("game_version","desconhecida"))
    def _call(self,message):
        if not self.file:raise IntegrationError("Game Bridge desconectado")
        self.file.write(json.dumps(message,separators=(",",":")).encode()+b"\n");self.file.flush();line=self.file.readline()
        if not line:raise IntegrationError("Game Bridge encerrou a conexão")
        response=json.loads(line)
        if response.get("ok") is False:raise IntegrationError(response.get("error","Comando rejeitado pelo jogo"))
        return response
    def execute(self,command:GameCommand):
        with self._lock:self._call({"type":"command","action":command.action,"intensity":command.intensity,"source_event_id":command.source_event_id})
    def _control(self,action:str):
        with self._lock:return self._call({"type":"control","action":action})
    def start_game(self):return self._control("start")
    def pause(self):return self._control("pause")
    def resume(self):return self._control("resume")
    def stop_game(self):return self._control("stop")
    def restart_game(self):return self._control("restart")
    def snapshot(self):
        with self._lock:return self._call({"type":"snapshot"}).get("state",{})
    def health(self):
        try:
            with self._lock:response=self._call({"type":"ping"})
            return HealthStatus("game-bridge",response.get("type")=="pong",f"{self.game_name} {self.game_version}".strip())
        except Exception as exc:return HealthStatus("game-bridge",False,str(exc))
    def disconnect(self):
        with self._lock:
            if self.file:
                try:self.file.close()
                except Exception:pass
            if self.sock:
                try:self.sock.close()
                except Exception:pass
            self.file=None;self.sock=None

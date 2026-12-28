from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Callable
from .domain import GameCommand, GiftEvent, HealthStatus

class GameAdapter(ABC):
    @abstractmethod
    def connect(self): ...
    @abstractmethod
    def disconnect(self): ...
    @abstractmethod
    def execute(self, command: GameCommand): ...
    @abstractmethod
    def health(self) -> HealthStatus: ...
    @abstractmethod
    def snapshot(self) -> dict: ...

class MockGameAdapter(GameAdapter):
    """Jogo determinístico com percepção suficiente para validar robôs de verdade."""
    def __init__(self):
        self.connected=False; self.score=0; self.last_action="idle"; self.fail_mode=False
        self.lane=1; self.obstacle_lane=None; self.airborne=False; self.alive=True; self.tick=0; self.deaths=0
        self.energy=100; self.distance=0; self.goal=100; self.completed=False; self.shield=0
    def connect(self): self.connected=True
    def disconnect(self): self.connected=False
    def execute(self, command: GameCommand):
        if not self.connected or self.fail_mode: raise RuntimeError("Jogo simulado indisponível")
        action=command.action; self.last_action=action
        if action=="left": self.lane=max(0,self.lane-1)
        elif action=="right": self.lane=min(2,self.lane+1)
        elif action=="jump": self.airborne=True
        elif action=="run": self.distance+=2;self.energy=max(0,self.energy-1)
        elif action=="rest": self.energy=min(100,self.energy+15)
        elif action=="collect": self.energy=min(100,self.energy+8);self.distance+=1
        elif action=="boost": self.distance+=5*max(1,command.intensity)
        elif action=="shield": self.shield=max(self.shield,3*max(1,command.intensity))
        elif action=="restart": self.alive=True; self.lane=1; self.obstacle_lane=None;self.energy=100;self.distance=0;self.completed=False
        elif action=="kill": self.alive=False; self.deaths+=1
        self.completed=self.distance>=self.goal
        self.score += max(1,command.intensity)*10 if self.alive else 0
    def advance(self):
        if not self.connected:return
        if self.obstacle_lane==self.lane and not self.airborne and self.shield<=0:self.alive=False;self.deaths+=1
        self.shield=max(0,self.shield-1)
        self.tick+=1; self.airborne=False
        self.obstacle_lane=self.tick%3 if self.tick%4==0 else None
    def health(self): return HealthStatus("mock-game",self.connected and not self.fail_mode,"Conectado" if self.connected and not self.fail_mode else "Indisponível")
    def snapshot(self): return {"connected":self.connected,"score":self.score,"last_action":self.last_action,"lane":self.lane,"obstacle_lane":self.obstacle_lane,"airborne":self.airborne,"alive":self.alive,"deaths":self.deaths,"tick":self.tick,"energy":self.energy,"distance":self.distance,"goal":self.goal,"completed":self.completed,"shield":self.shield}

class StreamController(ABC):
    @abstractmethod
    def start(self): ...
    @abstractmethod
    def stop(self): ...
    @abstractmethod
    def health(self): ...

class MockStreamController(StreamController):
    def __init__(self): self.running=False
    def start(self): self.running=True
    def stop(self): self.running=False
    def health(self): return HealthStatus("mock-stream",self.running,"Transmissão simulada ativa" if self.running else "Parada")

class EventSource(ABC):
    @abstractmethod
    def subscribe(self, callback: Callable[[GiftEvent],None]): ...

class SimulatorEventSource(EventSource):
    def __init__(self): self._callbacks=[]
    def subscribe(self, callback): self._callbacks.append(callback)
    def emit(self, event: GiftEvent):
        for callback in tuple(self._callbacks): callback(event)

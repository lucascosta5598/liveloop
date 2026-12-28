from __future__ import annotations
import heapq, itertools, threading, time
from collections import OrderedDict
from typing import Callable
from .adapters import GameAdapter
from .domain import GameCommand, GiftEvent, HealthStatus, Priority

class GiftEngine:
    def __init__(self, mappings: dict, adapter: GameAdapter, on_result: Callable | None=None, dedupe_limit=2000):
        self.mappings=mappings; self.adapter=adapter; self.on_result=on_result or (lambda *a:None)
        self._seen=OrderedDict(); self._cooldowns={}; self._queue=[]; self._counter=itertools.count(); self._lock=threading.RLock(); self._stop=threading.Event(); self._paused=threading.Event(); self._thread=None; self.dedupe_limit=dedupe_limit
    def accept(self,event:GiftEvent)->str:
        now=time.monotonic()
        with self._lock:
            if event.event_id in self._seen: return "duplicate"
            self._seen[event.event_id]=now
            while len(self._seen)>self.dedupe_limit: self._seen.popitem(last=False)
            rule=self.mappings.get(event.gift_name)
            if not rule: self.on_result(event,"unmapped"); return "unmapped"
            ready=self._cooldowns.get(event.gift_name,0)
            if now<ready: self.on_result(event,"cooldown"); return "cooldown"
            self._cooldowns[event.gift_name]=now+rule.get("cooldown_ms",0)/1000
            priority=Priority(rule.get("priority",20)); command=GameCommand(rule["action"],event.quantity,priority,event.event_id)
            heapq.heappush(self._queue,(-int(priority),next(self._counter),event,command)); self.on_result(event,"queued")
            return "queued"
    def process_one(self):
        with self._lock:
            if not self._queue:return False
            _,_,event,command=heapq.heappop(self._queue)
        try: self.adapter.execute(command); self.on_result(event,"executed")
        except Exception as exc: self.on_result(event,"failed",str(exc))
        return True
    def start(self):
        if self._thread and self._thread.is_alive(): return
        self._stop.clear(); self._thread=threading.Thread(target=self._run,daemon=True,name="gift-engine"); self._thread.start()
    def _run(self):
        while not self._stop.is_set():
            if self._paused.is_set():self._stop.wait(.02);continue
            if not self.process_one():self._stop.wait(.01)
    def pause(self):self._paused.set()
    def resume(self):self._paused.clear()
    def stop(self): self._stop.set(); self._paused.clear(); self._thread and self._thread.join(timeout=1)
    @property
    def queue_size(self):
        with self._lock:return len(self._queue)
    def health(self):
        running=bool(self._thread and self._thread.is_alive())
        return HealthStatus("gift-robot",running,f"Executando • fila {self.queue_size}" if running else "Parado")

class BotEngine:
    def __init__(self,adapter:GameAdapter,interval_ms=900,on_action=lambda *_:None): self.adapter=adapter; self.interval=interval_ms/1000; self.on_action=on_action; self._stop=threading.Event(); self._thread=None
    def start(self):
        if self._thread and self._thread.is_alive():return
        self._stop.clear(); self._thread=threading.Thread(target=self._run,daemon=True,name="bot-engine"); self._thread.start()
    def decide(self, state: dict) -> str:
        if not state.get("alive",True): return "restart"
        if state.get("completed"): return "restart"
        if state.get("energy",100)<15:return "rest"
        if state.get("obstacle_lane")==state.get("lane"):
            return "left" if state.get("lane",1)>0 else "right"
        return "run"
    def step(self):
        if hasattr(self.adapter,"advance"): self.adapter.advance()
        action=self.decide(self.adapter.snapshot())
        self.adapter.execute(GameCommand(action,priority=Priority.LOW));self.on_action(action);return action
    def _run(self):
        while not self._stop.wait(self.interval):
            try:self.step()
            except Exception as exc:self.on_action("failed",str(exc))
    def stop(self):self._stop.set();self._thread and self._thread.join(timeout=1)
    def health(self):
        running=bool(self._thread and self._thread.is_alive())
        return HealthStatus("player-bot",running,"Jogando automaticamente" if running else "Parado")

class Watchdog:
    def __init__(self,checks:dict[str,Callable],on_status:Callable,interval_ms=1500,recoveries:dict[str,Callable]|None=None): self.checks=checks;self.on_status=on_status;self.recoveries=recoveries or {};self.interval=interval_ms/1000;self._stop=threading.Event();self._thread=None
    def start(self):
        self._stop.clear();self._thread=threading.Thread(target=self._run,daemon=True,name="watchdog");self._thread.start()
    def _run(self):
        while not self._stop.wait(self.interval):
            for name,check in self.checks.items():
                try:
                    status=check();self.on_status(status)
                    if not status.healthy and name in self.recoveries:
                        try:self.recoveries[name]()
                        except Exception:pass
                except Exception as exc:self.on_status(type("Status",(),{"component":name,"healthy":False,"message":str(exc)})())
    def stop(self):self._stop.set();self._thread and self._thread.join(timeout=1)
    def health(self):
        running=bool(self._thread and self._thread.is_alive())
        return HealthStatus("recovery-robot",running,"Monitorando módulos" if running else "Parado")

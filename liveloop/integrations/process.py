from __future__ import annotations

import os
import subprocess
import sys
import threading
import ctypes
from pathlib import Path

from ..domain import HealthStatus


def application_root() -> Path:
    if getattr(sys,"frozen",False):return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


class ManagedProcess:
    """Starts only an explicitly configured executable, without a shell."""

    def __init__(self,name:str,executable:str,args=None,cwd:str|None=None,hidden=False,root:Path|None=None):
        self.name=name;self.root=(root or application_root()).resolve();self.executable=self._resolve(executable)
        self.args=[self._expand(str(value)) for value in (args or [])];self.cwd=self._resolve(cwd) if cwd else self.executable.parent
        self.hidden=bool(hidden);self.process:subprocess.Popen|None=None;self._lock=threading.RLock()
    def _expand(self,value:str)->str:return value.replace("{APP_ROOT}",str(self.root))
    def _resolve(self,value:str|Path)->Path:
        path=Path(self._expand(str(value)))
        return path.resolve() if path.is_absolute() else (self.root/path).resolve()
    def start(self):
        with self._lock:
            if self.is_running:return self.process
            if not self.executable.is_file():raise FileNotFoundError(f"Executável de {self.name} não encontrado: {self.executable}")
            if not self.cwd.is_dir():raise FileNotFoundError(f"Pasta de {self.name} não encontrada: {self.cwd}")
            startupinfo=None;creationflags=0
            if os.name=="nt":
                creationflags=getattr(subprocess,"CREATE_NEW_PROCESS_GROUP",0)
                if self.hidden:
                    startupinfo=subprocess.STARTUPINFO();startupinfo.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startupinfo.wShowWindow=0
            self.process=subprocess.Popen([str(self.executable),*self.args],cwd=str(self.cwd),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,startupinfo=startupinfo,creationflags=creationflags,shell=False)
            return self.process
    @property
    def is_running(self):return bool(self.process and self.process.poll() is None)
    def _request_windows_close(self):
        if os.name!="nt" or not self.process:return 0
        user32=ctypes.windll.user32;target_pid=self.process.pid;closed=[]
        callback_type=ctypes.WINFUNCTYPE(ctypes.c_bool,ctypes.c_void_p,ctypes.c_void_p)
        @callback_type
        def visit(hwnd,_lparam):
            pid=ctypes.c_ulong();user32.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            if pid.value==target_pid:
                user32.PostMessageW(hwnd,0x0010,0,0);closed.append(int(hwnd))
            return True
        user32.EnumWindows(visit,0)
        return len(closed)
    def stop(self,timeout=8):
        with self._lock:
            if not self.is_running:return
            if self._request_windows_close():
                try:self.process.wait(timeout=min(timeout,6));return
                except subprocess.TimeoutExpired:pass
            self.process.terminate()
            try:self.process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=3)
    def health(self):return HealthStatus(f"process-{self.name}",self.is_running,"Executando" if self.is_running else "Parado")


def build_managed_process(name:str,config:dict|None,extra_args=None)->ManagedProcess|None:
    if not config or not config.get("enabled") or not config.get("executable"):return None
    return ManagedProcess(name,config["executable"],[*(config.get("args") or []),*(extra_args or [])],config.get("cwd"),config.get("hidden",False))

from __future__ import annotations
import base64, ctypes, sys
from ctypes import wintypes
from pathlib import Path

class SecretStore:
    """Abstração de segredos; usa DPAPI no Windows e nunca grava texto puro."""
    def __init__(self, directory: Path): directory.mkdir(parents=True,exist_ok=True); self.directory=directory
    def _path(self, key: str):
        safe="".join(c for c in key if c.isalnum() or c in "-_")
        if not safe: raise ValueError("Nome de segredo inválido")
        return self.directory/(safe+".secret")
    def set(self, key: str, value: str):
        if sys.platform != "win32": raise RuntimeError("DPAPI disponível apenas no Windows")
        self._path(key).write_bytes(base64.b64encode(self._protect(value.encode())))
    def get(self, key: str) -> str | None:
        path=self._path(key)
        if not path.exists(): return None
        if sys.platform != "win32": raise RuntimeError("DPAPI disponível apenas no Windows")
        return self._unprotect(base64.b64decode(path.read_bytes())).decode()
    @staticmethod
    def _blob(data: bytes):
        buf=ctypes.create_string_buffer(data); return DATA_BLOB(len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_byte))),buf
    def _protect(self, data: bytes):
        src,buf=self._blob(data); out=DATA_BLOB()
        if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src),"LiveLoop",None,None,None,1,ctypes.byref(out)): raise ctypes.WinError()
        try: return ctypes.string_at(out.pbData,out.cbData)
        finally: ctypes.windll.kernel32.LocalFree(out.pbData)
    def _unprotect(self, data: bytes):
        src,buf=self._blob(data); out=DATA_BLOB()
        if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src),None,None,None,None,1,ctypes.byref(out)): raise ctypes.WinError()
        try: return ctypes.string_at(out.pbData,out.cbData)
        finally: ctypes.windll.kernel32.LocalFree(out.pbData)

class DATA_BLOB(ctypes.Structure):
    _fields_=[("cbData",wintypes.DWORD),("pbData",ctypes.POINTER(ctypes.c_byte))]


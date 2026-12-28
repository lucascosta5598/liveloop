from __future__ import annotations

import ctypes
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol

from .domain import GameCommand, HealthStatus


@dataclass(slots=True)
class ScreenRegion:
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0

    def valid(self) -> bool:
        return self.x >= 0 and self.y >= 0 and self.width > 0 and self.height > 0


@dataclass(slots=True)
class GameCalibration:
    schema_version: int = 1
    game_id: str = "pending"
    display_name: str = "Jogo ainda não adquirido"
    window_title: str = ""
    executable_name: str = ""
    capture_region: ScreenRegion = field(default_factory=ScreenRegion)
    input_enabled: bool = False
    dry_run: bool = True
    confidence_threshold: float = 0.80
    action_keys: dict[str, str] = field(
        default_factory=lambda: {
            "forward": "W",
            "run": "W",
            "left": "A",
            "right": "D",
            "back": "S",
            "jump": "SPACE",
            "restart": "R",
        }
    )
    notes: str = "Calibrar após instalar o jogo autorizado."

    @classmethod
    def from_dict(cls, value: dict | None) -> "GameCalibration":
        value = dict(value or {})
        region = value.pop("capture_region", {})
        known = {key: value[key] for key in cls.__dataclass_fields__ if key in value}
        result = cls(**known)
        result.capture_region = ScreenRegion(**{
            key: int(region.get(key, 0)) for key in ("x", "y", "width", "height")
        })
        return result

    def to_dict(self) -> dict:
        return asdict(self)

    def validate(self, require_input: bool = False) -> list[str]:
        problems = []
        if self.schema_version != 1:
            problems.append("Versão de calibração incompatível")
        if not self.window_title.strip():
            problems.append("Título da janela não informado")
        if not self.executable_name.strip():
            problems.append("Executável do jogo não informado")
        if not 0.50 <= float(self.confidence_threshold) <= 1.0:
            problems.append("Confiança deve ficar entre 0,50 e 1,00")
        if require_input and (not self.input_enabled or self.dry_run):
            problems.append("Controle real ainda está bloqueado")
        return problems


@dataclass(slots=True)
class WindowInfo:
    handle: int
    title: str
    pid: int
    region: ScreenRegion


class WindowLocator(Protocol):
    def find(self, title: str, executable_name: str = "") -> WindowInfo | None: ...
    def is_foreground(self, window: WindowInfo) -> bool: ...


class WindowsWindowLocator:
    """Read-only discovery of a visible top-level Windows game window."""

    def find(self, title: str, executable_name: str = "") -> WindowInfo | None:
        if sys.platform != "win32" or not title.strip():
            return None
        user32 = ctypes.windll.user32
        matches: list[WindowInfo] = []

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        @callback_type
        def visit(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            found_title = buffer.value
            if title.casefold() not in found_title.casefold():
                return True
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            rect = RECT()
            if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
                return True
            origin = POINT(0, 0)
            user32.ClientToScreen(hwnd, ctypes.byref(origin))
            region = ScreenRegion(origin.x, origin.y, rect.right - rect.left, rect.bottom - rect.top)
            matches.append(WindowInfo(int(hwnd), found_title, int(pid.value), region))
            return False

        user32.EnumWindows(visit, 0)
        return matches[0] if matches else None

    def is_foreground(self, window: WindowInfo) -> bool:
        return sys.platform == "win32" and int(ctypes.windll.user32.GetForegroundWindow()) == window.handle


class KeySender(Protocol):
    def press(self, key: str, duration_ms: int) -> None: ...


class WindowsKeySender:
    KEY_CODES = {
        "W": 0x57,
        "A": 0x41,
        "S": 0x53,
        "D": 0x44,
        "R": 0x52,
        "SPACE": 0x20,
        "ENTER": 0x0D,
        "ESC": 0x1B,
        "SHIFT": 0x10,
    }

    def press(self, key: str, duration_ms: int) -> None:
        if sys.platform != "win32":
            raise RuntimeError("Entrada real disponível apenas no Windows")
        key = key.upper()
        if key not in self.KEY_CODES:
            raise ValueError(f"Tecla não permitida: {key}")
        code = self.KEY_CODES[key]
        ctypes.windll.user32.keybd_event(code, 0, 0, 0)
        time.sleep(max(0.01, min(duration_ms, 2000) / 1000))
        ctypes.windll.user32.keybd_event(code, 0, 0x0002, 0)


class SafeInputController:
    """Foreground-guarded keyboard output; dry-run is the immutable default."""

    def __init__(self, calibration: GameCalibration, locator: WindowLocator | None = None, sender: KeySender | None = None):
        self.calibration = calibration
        self.locator = locator or WindowsWindowLocator()
        self.sender = sender or WindowsKeySender()
        self.history: list[dict] = []

    def execute(self, action: str, duration_ms: int = 70) -> dict:
        key = self.calibration.action_keys.get(action)
        if not key:
            raise ValueError(f"Ação sem tecla calibrada: {action}")
        window = self.locator.find(self.calibration.window_title, self.calibration.executable_name)
        record = {"action": action, "key": key, "dry_run": self.calibration.dry_run, "at": time.time()}
        if self.calibration.dry_run:
            record["result"] = "simulated"
            self.history.append(record)
            return record
        if not self.calibration.input_enabled:
            raise PermissionError("Controle real bloqueado no perfil")
        if window is None:
            raise RuntimeError("Janela calibrada não encontrada")
        if not self.locator.is_foreground(window):
            raise RuntimeError("Controle bloqueado: o jogo não está em primeiro plano")
        self.sender.press(key, duration_ms)
        record["result"] = "sent"
        record["pid"] = window.pid
        self.history.append(record)
        return record


class CalibrationStore:
    def __init__(self, path: Path):
        self.path = path

    def save(self, calibration: GameCalibration) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(calibration.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, self.path)
        return self.path

    def load(self) -> GameCalibration:
        if not self.path.is_file():
            return GameCalibration()
        return GameCalibration.from_dict(json.loads(self.path.read_text(encoding="utf-8")))


class CalibratedInputGameAdapter:
    """Generic adapter ready for a future authorized, calibrated game profile."""

    def __init__(self, calibration: GameCalibration, controller: SafeInputController | None = None):
        self.calibration = calibration
        self.controller = controller or SafeInputController(calibration)
        self.connected = False
        self.last_action = "idle"
        self.score = 0

    def connect(self):
        problems = self.calibration.validate(require_input=not self.calibration.dry_run)
        if problems:
            raise RuntimeError("Calibração incompleta: " + "; ".join(problems))
        if not self.calibration.dry_run and self.controller.locator.find(
            self.calibration.window_title, self.calibration.executable_name
        ) is None:
            raise RuntimeError("Janela calibrada não encontrada")
        self.connected = True

    def disconnect(self):
        self.connected = False

    def execute(self, command: GameCommand):
        if not self.connected:
            raise RuntimeError("Adaptador calibrado desconectado")
        self.controller.execute(command.action, min(600, 70 * max(1, command.intensity)))
        self.last_action = command.action
        self.score += max(1, command.intensity)

    def health(self) -> HealthStatus:
        mode = "ensaio seguro" if self.calibration.dry_run else "controle real"
        return HealthStatus("calibrated-game", self.connected, f"{mode} conectado" if self.connected else "Desconectado")

    def snapshot(self) -> dict:
        return {
            "connected": self.connected,
            "adapter": type(self).__name__,
            "score": self.score,
            "last_action": self.last_action,
            "alive": True,
            "energy": 100,
            "completed": False,
            "calibration": self.calibration.to_dict(),
        }


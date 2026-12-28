from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Callable

from .domain import HealthStatus, utc_now


class AvatarEngine:
    """Small runtime that maps product events to validated avatar reactions.

    The 3D renderer is intentionally replaceable. Today the engine drives the
    pre-rendered transparent poses used by the local overlay and exposes the
    matching GLB animation name for a future real-time renderer.
    """

    DEFAULT_REACTIONS = {
        "idle": "Idle",
        "gift_low": "Acknowledge",
        "gift_high": "SurpriseSubtle",
        "damage": "DamageFlinch",
        "victory": "CelebrateSubtle",
        "focus": "Focus",
    }

    def __init__(
        self,
        manifest_path: Path | None,
        on_change: Callable[[dict], None] | None = None,
    ):
        self.manifest_path = manifest_path
        self.on_change = on_change or (lambda _state: None)
        self._lock = threading.RLock()
        self._running = False
        self._expires_at = 0.0
        self._state = {
            "reaction": "idle",
            "animation": "Idle",
            "image": "",
            "detail": "Aguardando evento",
            "updated_at": utc_now(),
        }
        self.manifest = self._load_manifest()
        self._apply("idle", "Aguardando evento", 0)

    def _load_manifest(self) -> dict:
        if not self.manifest_path or not self.manifest_path.is_file():
            return {
                "name": "Avatar não configurado",
                "reactions": dict(self.DEFAULT_REACTIONS),
                "reaction_previews": {},
            }
        data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        reactions = data.get("reactions", {})
        missing = sorted(set(self.DEFAULT_REACTIONS) - set(reactions))
        if missing:
            raise ValueError("Manifesto do avatar incompleto: " + ", ".join(missing))
        return data

    @property
    def asset_dir(self) -> Path | None:
        return self.manifest_path.parent if self.manifest_path else None

    def start(self):
        self._running = True
        self.react("idle", "Avatar pronto", hold_seconds=0)

    def stop(self):
        self._running = False
        self.react("idle", "Avatar em espera", hold_seconds=0)

    def _apply(self, reaction: str, detail: str, hold_seconds: float):
        if reaction not in self.manifest.get("reactions", {}):
            raise ValueError(f"Reação desconhecida: {reaction}")
        image = self.manifest.get("reaction_previews", {}).get(reaction, "")
        self._state = {
            "reaction": reaction,
            "animation": self.manifest["reactions"][reaction],
            "image": image,
            "detail": detail,
            "updated_at": utc_now(),
        }
        self._expires_at = time.monotonic() + hold_seconds if hold_seconds > 0 else 0.0
        self.on_change(dict(self._state))

    def react(self, reaction: str, detail: str = "", hold_seconds: float = 2.2) -> dict:
        with self._lock:
            self._apply(reaction, detail or reaction, hold_seconds)
            return dict(self._state)

    def snapshot(self) -> dict:
        with self._lock:
            if self._expires_at and time.monotonic() >= self._expires_at:
                self._apply("idle", "Aguardando evento", 0)
            return dict(self._state)

    def health(self) -> HealthStatus:
        manifest_ok = bool(self.manifest_path and self.manifest_path.is_file())
        previews = self.manifest.get("reaction_previews", {})
        images_ok = bool(
            manifest_ok
            and self.asset_dir
            and all((self.asset_dir / item).is_file() for item in previews.values())
        )
        healthy = manifest_ok and len(previews) >= len(self.DEFAULT_REACTIONS) and images_ok
        status = "Ativo" if self._running else "Pronto"
        detail = f"{status} • {len(previews)} reações visuais" if healthy else "Ativos do avatar incompletos"
        return HealthStatus("avatar-engine", healthy, detail)


from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from liveloop.config import ProfileManager
from liveloop.core import LiveLoopCore
from liveloop.domain import SessionState


REQUIRED_FILES = (
    "LiveLoop.exe",
    "work/portable/obs/bin/64bit/obs64.exe",
    "assets/avatar/liveloop-human-balaclava-v1.glb",
    "assets/avatar/liveloop-human-balaclava-v1.blend",
    "assets/avatar/avatar_manifest.json",
    "assets/avatar/reactions/avatar-idle.png",
)


def verify(install_root: Path, data_dir: Path) -> dict:
    missing = [name for name in REQUIRED_FILES if not (install_root / name).is_file()]
    if missing:
        raise RuntimeError(f"Arquivos ausentes no pacote: {missing}")

    core = LiveLoopCore(data_dir)
    try:
        profile_id = core.profiles.create(
            "Auditoria do pacote instalado",
            ProfileManager.studio_without_game_config(install_root),
        )
        core.activate_profile(profile_id)
        process_arguments = " ".join(core.stream_process.args)
        if core.secrets.get("obs_password") in process_arguments:
            raise RuntimeError("Segredo do OBS exposto na linha de comando")

        checks = core.preflight()
        if not all(item[1] for item in checks):
            raise RuntimeError(f"Preflight reprovado: {checks}")
        core.start()
        before = core.game.snapshot()
        for index, gift in enumerate(("Rose", "TikTok", "Lion"), start=1):
            core.simulate(gift, "auditoria", event_id=f"installed-{index}")
        time.sleep(3)
        after = core.game.snapshot()
        outcomes = [
            row["outcome"]
            for row in core.db.query(
                "SELECT outcome FROM gift_events WHERE session_id=? ORDER BY id",
                (core.session_id,),
            )
        ]
        diagnostics = core.diagnostics()
        scene_list = core.stream.request("GetSceneList")
        live_items = core.stream.request(
            "GetSceneItemList", {"sceneName": core.stream.LIVE_SCENE}
        )["sceneItems"]
        if outcomes != ["executed", "executed", "executed"]:
            raise RuntimeError(f"Resultados de Gifts inesperados: {outcomes}")
        if not all(robot["healthy"] for robot in diagnostics["robots"]):
            raise RuntimeError(f"Robôs não saudáveis: {diagnostics['robots']}")
        if core.stream.LIVE_SCENE not in [scene["sceneName"] for scene in scene_list["scenes"]]:
            raise RuntimeError("Cena principal do LiveLoop ausente no OBS")
        core.stop()
        if core.state is not SessionState.COMPLETED:
            raise RuntimeError(f"Sessão não finalizou corretamente: {core.state.value}")
        return {
            "checks": checks,
            "gift_outcomes": outcomes,
            "game_before": before,
            "game_after": after,
            "robots": diagnostics["robots"],
            "live_sources": [item["sourceName"] for item in live_items],
            "final_state": core.state.value,
            "game_target_status": core.config["game"]["target_status"],
            "game_process_running": bool(core.game_process and core.game_process.is_running),
            "obs_process_running": core.stream_process.is_running,
        }
    finally:
        core.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("install_root", type=Path)
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.install_root.resolve(), args.data_dir.resolve()), indent=2))
    print("LIVELOOP_INSTALLED_BUNDLE_OK")

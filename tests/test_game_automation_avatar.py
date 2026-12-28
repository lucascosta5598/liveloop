import json
import tempfile
import time
import unittest
from pathlib import Path

from liveloop.avatar import AvatarEngine
from liveloop.core import LiveLoopCore
from liveloop.game_automation import (
    CalibrationStore,
    GameCalibration,
    SafeInputController,
    ScreenRegion,
    WindowInfo,
)


class FakeLocator:
    def __init__(self, found=True, foreground=True):
        self.found = found
        self.foreground = foreground

    def find(self, _title, _executable=""):
        return WindowInfo(100, "Test Game", 99, ScreenRegion(0, 0, 1280, 720)) if self.found else None

    def is_foreground(self, _window):
        return self.foreground


class FakeSender:
    def __init__(self):
        self.calls = []

    def press(self, key, duration_ms):
        self.calls.append((key, duration_ms))


class CalibrationTests(unittest.TestCase):
    def test_calibration_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = CalibrationStore(Path(tmp) / "game.json")
            original = GameCalibration(display_name="Authorized Game", window_title="Game", executable_name="game.exe")
            store.save(original)
            loaded = store.load()
            self.assertEqual(loaded.display_name, original.display_name)
            self.assertEqual(loaded.action_keys["jump"], "SPACE")

    def test_dry_run_never_sends_keyboard_input(self):
        calibration = GameCalibration(window_title="Game", executable_name="game.exe", dry_run=True)
        sender = FakeSender()
        result = SafeInputController(calibration, FakeLocator(found=False), sender).execute("jump")
        self.assertEqual(result["result"], "simulated")
        self.assertEqual(sender.calls, [])

    def test_real_input_requires_foreground_game(self):
        calibration = GameCalibration(window_title="Game", executable_name="game.exe", dry_run=False, input_enabled=True)
        sender = FakeSender()
        with self.assertRaises(RuntimeError):
            SafeInputController(calibration, FakeLocator(foreground=False), sender).execute("jump")
        self.assertEqual(sender.calls, [])

    def test_real_input_sends_only_calibrated_key(self):
        calibration = GameCalibration(window_title="Game", executable_name="game.exe", dry_run=False, input_enabled=True)
        sender = FakeSender()
        result = SafeInputController(calibration, FakeLocator(), sender).execute("jump", 80)
        self.assertEqual(result["result"], "sent")
        self.assertEqual(sender.calls, [("SPACE", 80)])


class AvatarTests(unittest.TestCase):
    @property
    def manifest(self):
        return Path(__file__).resolve().parents[1] / "assets" / "avatar" / "avatar_manifest.json"

    def test_manifest_has_all_subtle_reactions_and_images(self):
        avatar = AvatarEngine(self.manifest)
        self.assertTrue(avatar.health().healthy)
        self.assertEqual(set(avatar.manifest["reactions"]), set(AvatarEngine.DEFAULT_REACTIONS))
        for relative in avatar.manifest["reaction_previews"].values():
            self.assertTrue((self.manifest.parent / relative).is_file())

    def test_reaction_returns_to_idle(self):
        avatar = AvatarEngine(self.manifest)
        avatar.react("gift_low", hold_seconds=0.01)
        time.sleep(0.02)
        self.assertEqual(avatar.snapshot()["reaction"], "idle")

    def test_gift_drives_avatar_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            core = LiveLoopCore(Path(tmp))
            try:
                core.start()
                core.simulate("TikTok", "alice")
                time.sleep(0.15)
                self.assertEqual(core.avatar.snapshot()["reaction"], "gift_high")
            finally:
                core.close()


if __name__ == "__main__":
    unittest.main()

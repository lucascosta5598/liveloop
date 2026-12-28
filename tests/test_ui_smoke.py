import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from liveloop.app import LiveLoopApp, NAV_ITEMS
from liveloop.core import LiveLoopCore


class UiSmokeTests(unittest.TestCase):
    def test_every_operator_page_renders_without_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            core = LiveLoopCore(Path(tmp))
            try:
                app = LiveLoopApp(core)
            except tk.TclError as exc:
                core.close()
                self.skipTest(f"Tk indisponível: {exc}")
            try:
                app.withdraw()
                for page in NAV_ITEMS:
                    app._show(page)
                    app.update_idletasks()
                    self.assertEqual(app.page_title.cget("text"), page)
                    self.assertGreater(len(app.content.winfo_children()), 0)
                app._show("Visão geral")
                self.assertEqual(app.open_game_btn.cget("text"), "Abrir jogo")
            finally:
                app._close()


if __name__ == "__main__":
    unittest.main()

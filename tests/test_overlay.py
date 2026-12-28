import json, urllib.request, unittest
from liveloop.overlay import OverlayEngine

class OverlayTests(unittest.TestCase):
    def test_local_overlay_serves_and_updates(self):
        overlay=OverlayEngine();overlay.start()
        try:
            html=urllib.request.urlopen(overlay.url,timeout=2).read();self.assertIn(b"LiveLoop",html);overlay.publish("Rose","alice");state=json.load(urllib.request.urlopen(overlay.url+"state.json",timeout=2));self.assertEqual(state["gift"],"Rose");self.assertTrue(overlay.health().healthy)
        finally:overlay.stop()

if __name__=="__main__":unittest.main()

import json
import sys
import tempfile
import unittest
from unittest.mock import Mock
from pathlib import Path

from liveloop.config import ProfileManager
from liveloop.integrations.obs import ObsWebSocketController, provision_obs_websocket_config, provision_portable_obs_user_config, recover_portable_obs_sentinels
from liveloop.integrations.process import ManagedProcess
from liveloop.core import LiveLoopCore


class FakeObs(ObsWebSocketController):
    def __init__(self):
        super().__init__(auto_start_stream=False);self.connected=True;self.scenes={"Cena":[]};self.inputs={};self.current="Cena";self.next_id=1
    def request(self,kind,data=None):
        data=data or {}
        if kind=="GetSceneList":return {"scenes":[{"sceneName":name} for name in self.scenes],"currentProgramSceneName":self.current}
        if kind=="CreateScene":self.scenes[data["sceneName"]]=[];return {}
        if kind=="GetSceneItemList":return {"sceneItems":list(self.scenes[data["sceneName"]])}
        if kind=="GetInputList":return {"inputs":[{"inputName":name} for name in self.inputs]}
        if kind=="CreateInput":
            item={"sourceName":data["inputName"],"sceneItemId":self.next_id,"sceneItemEnabled":data["sceneItemEnabled"]};self.next_id+=1;self.inputs[data["inputName"]]=data["inputSettings"];self.scenes[data["sceneName"]].append(item);return {"sceneItemId":item["sceneItemId"]}
        if kind=="CreateSceneItem":
            item={"sourceName":data["sourceName"],"sceneItemId":self.next_id,"sceneItemEnabled":True};self.next_id+=1;self.scenes[data["sceneName"]].append(item);return {"sceneItemId":item["sceneItemId"]}
        if kind=="SetInputSettings":self.inputs[data["inputName"]].update(data["inputSettings"]);return {}
        if kind=="SetCurrentProgramScene":self.current=data["sceneName"];return {}
        if kind=="SetSceneItemTransform":return {}
        raise AssertionError(kind)


class ObsSceneTests(unittest.TestCase):
    def test_scene_setup_is_idempotent(self):
        obs=FakeObs();obs.prepare_scenes("http://127.0.0.1:9999/","C:/avatar.png");obs.prepare_scenes("http://127.0.0.1:8888/","C:/avatar.png")
        self.assertEqual(obs.current,obs.LIVE_SCENE);self.assertEqual([x["sourceName"] for x in obs.scenes[obs.LIVE_SCENE]],[obs.GAME_INPUT,obs.OVERLAY_INPUT]);self.assertEqual([x["sourceName"] for x in obs.scenes[obs.STANDBY_SCENE]],[obs.STANDBY_INPUT]);self.assertEqual(obs.inputs[obs.OVERLAY_INPUT]["url"],"http://127.0.0.1:8888/")
    def test_websocket_config_keeps_authentication_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"config.json";provision_obs_websocket_config(path,"private",4455);data=json.loads(path.read_text())
            self.assertTrue(data["server_enabled"]);self.assertTrue(data["auth_required"]);self.assertEqual(data["server_password"],"private")
    def test_only_valid_zero_byte_obs_sentinels_are_recovered(self):
        with tempfile.TemporaryDirectory() as tmp:
            config=Path(tmp)/"obs-studio/plugin_config/obs-websocket/config.json";sentinel=Path(tmp)/"obs-studio/.sentinel";sentinel.mkdir(parents=True);valid=sentinel/"run_3bdc65c0-019e-4505-9a8b-9068fcfd4b90";valid.touch();keep=sentinel/"notes.txt";keep.write_text("keep")
            self.assertEqual(recover_portable_obs_sentinels(config),1);self.assertFalse(valid.exists());self.assertTrue(keep.exists())
    def test_portable_obs_first_run_modal_is_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            config=Path(tmp)/"obs-studio/plugin_config/obs-websocket/config.json";user_path=provision_portable_obs_user_config(config);content=user_path.read_text(encoding="utf-8")
            self.assertIn("FirstRun=false",content);self.assertIn("SysTrayEnabled=true",content);self.assertIn("ConfirmOnExit=false",content)
            import configparser
            parser=configparser.ConfigParser(interpolation=None);parser.read(user_path,encoding="utf-8")
            self.assertEqual(parser.get("General","ConfirmOnExit"),"false")


class ProcessTests(unittest.TestCase):
    def test_managed_process_starts_and_stops_without_shell(self):
        process=ManagedProcess("test",sys.executable,["-c","import time;time.sleep(20)"],hidden=True)
        process.start();self.assertTrue(process.is_running);process.stop();self.assertFalse(process.is_running)
    def test_public_studio_is_honest_about_missing_commercial_game(self):
        config=ProfileManager.local_studio_config(Path("C:/LiveLoop"));self.assertEqual(config["game"]["adapter"],"mock");self.assertEqual(config["game"]["target_status"],"awaiting_game");self.assertEqual(config["stream"]["provider"],"obs");self.assertFalse(config["stream"]["start_stream"]);self.assertIn("human-balaclava",config["avatar"]["preview_path"])
    def test_internal_lab_remains_available_only_as_fixture(self):
        config=ProfileManager.development_lab_config(Path("C:/LiveLoop"));self.assertEqual(config["game"]["adapter"],"bridge");self.assertEqual(config["game"]["target_status"],"internal_fixture")
    def test_owned_snake_arena_has_direct_panel_bridge(self):
        config=ProfileManager.snake_arena_config(Path("C:/LiveLoop"));self.assertEqual(config["game"]["adapter"],"bridge");self.assertEqual(config["game"]["target_status"],"owned_game");self.assertIn("liveloop-snake-arena"," ".join(config["game"]["process"]["args"]));self.assertEqual(config["stream"]["provider"],"mock")
    def test_obs_password_is_not_added_to_process_arguments(self):
        core=object.__new__(LiveLoopCore);core.config={"stream":{"provider":"obs","port":4455,"process":{"executable":"obs64.exe"}}};core.secrets=Mock();core.secrets.get.return_value="top-secret";core.db=Mock();core.stream_process=None
        with unittest.mock.patch("liveloop.core.build_managed_process") as build:
            core._build_stream()
        args=build.call_args.args[2];self.assertNotIn("top-secret"," ".join(args));self.assertIn("--websocket_port=4455",args)
    def test_close_releases_processes_outside_live_state(self):
        core=object.__new__(LiveLoopCore);core.state=__import__("liveloop.domain",fromlist=["SessionState"]).SessionState.FAILED;core._shutdown_modules=Mock()
        core.close();core._shutdown_modules.assert_called_once_with()


if __name__=="__main__":unittest.main()

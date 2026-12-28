import tempfile, time, unittest
from pathlib import Path
from liveloop.adapters import MockGameAdapter
from liveloop.config import ProfileManager
from liveloop.core import LiveLoopCore
from liveloop.domain import GiftEvent, SessionState
from liveloop.engines import BotEngine, GiftEngine
from liveloop.security import SecretStore

class CoreTests(unittest.TestCase):
    def setUp(self): self.tmp=tempfile.TemporaryDirectory();self.core=LiveLoopCore(Path(self.tmp.name))
    def tearDown(self): self.core.stop();self.tmp.cleanup()
    def test_full_session_lifecycle(self):
        self.assertEqual(self.core.state,SessionState.DRAFT);self.core.start();self.assertEqual(self.core.state,SessionState.LIVE);self.core.pause();self.assertEqual(self.core.state,SessionState.PAUSED);self.core.resume();self.core.stop();self.assertEqual(self.core.state,SessionState.COMPLETED)
    def test_simulated_gift_reaches_game(self):
        self.core.start();event=self.core.simulate("TikTok","alice");time.sleep(.15);rows=self.core.db.query("SELECT outcome FROM gift_events WHERE event_id=?",(event.event_id,));self.assertEqual(rows[0]["outcome"],"executed")
    def test_audit_records_state_transitions(self):
        self.core.preflight();rows=self.core.db.query("SELECT action FROM audit_log");self.assertGreaterEqual(len(rows),2)
    def test_crashed_session_is_recovered_on_next_start(self):
        self.core.start();session_id=self.core.session_id;self.core.watchdog.stop();self.core.bot.stop();self.core.gifts.stop();self.core.overlay.stop();self.core.stream.stop();self.core.game.disconnect();reloaded=LiveLoopCore(Path(self.tmp.name));row=reloaded.db.query("SELECT state,ended_at FROM sessions WHERE id=?",(session_id,))[0];self.assertEqual(row["state"],"FAILED");self.assertTrue(row["ended_at"]);self.core.state=SessionState.FAILED
    def test_snake_gift_simulator_is_available_without_live_session(self):
        gift,outcome=self.core.simulate_snake_gift("Heart Me","alice",event_id="snake-1")
        self.assertEqual(outcome,"queued");self.assertEqual(gift.sender,"alice");self.assertEqual(len(self.core.snake.apples),10)
        self.assertEqual(self.core.diagnostics()["snake"]["collisions"],0)
    def test_reset_snake_creates_a_new_organic_route(self):
        previous=self.core.snake.route.cells;self.core.reset_snake()
        self.assertNotEqual(self.core.snake.route.cells,previous)
        self.assertEqual(self.core.snake.snapshot()["collisions"],0)
    def test_open_game_starts_configured_process_without_starting_session(self):
        class FakeProcess:
            pid=7312
            def __init__(self):self.started=False
            def start(self):self.started=True;return self
        process=FakeProcess();self.core.game_process=process
        self.assertEqual(self.core.open_game(),7312);self.assertTrue(process.started);self.assertEqual(self.core.state,SessionState.DRAFT)

class GiftEngineTests(unittest.TestCase):
    def test_deduplication_and_cooldown(self):
        game=MockGameAdapter();game.connect();results=[];engine=GiftEngine({"Rose":{"action":"boost","cooldown_ms":500,"priority":20}},game,lambda e,o,*x:results.append(o))
        event=GiftEvent("Rose",event_id="same");self.assertEqual(engine.accept(event),"queued");self.assertEqual(engine.accept(event),"duplicate");self.assertEqual(engine.accept(GiftEvent("Rose")),"cooldown")
    def test_priority_queue(self):
        game=MockGameAdapter();game.connect();engine=GiftEngine({"Low":{"action":"low","priority":10},"High":{"action":"high","priority":40}},game)
        engine.accept(GiftEvent("Low"));engine.accept(GiftEvent("High"));engine.process_one();self.assertEqual(game.last_action,"high")
    def test_pause_holds_queue(self):
        game=MockGameAdapter();game.connect();engine=GiftEngine({"Rose":{"action":"boost","priority":20}},game);engine.start();engine.pause();engine.accept(GiftEvent("Rose"));time.sleep(.1);self.assertEqual(engine.queue_size,1);engine.resume();time.sleep(.1);self.assertEqual(engine.queue_size,0);engine.stop()

class BotTests(unittest.TestCase):
    def test_bot_restarts_dead_character(self):
        game=MockGameAdapter();game.connect();game.alive=False;bot=BotEngine(game);self.assertEqual(bot.step(),"restart");self.assertTrue(game.alive)
    def test_bot_avoids_obstacle(self):
        game=MockGameAdapter();game.connect();game.tick=3;game.lane=1;bot=BotEngine(game);self.assertEqual(bot.step(),"left");self.assertEqual(game.lane,0)
    def test_bot_survives_long_simulation(self):
        game=MockGameAdapter();game.connect();bot=BotEngine(game)
        for _ in range(500):bot.step()
        self.assertTrue(game.alive);self.assertEqual(game.deaths,0);self.assertEqual(game.tick,500)
    def test_bot_recovers_energy(self):
        game=MockGameAdapter();game.connect();game.energy=10;bot=BotEngine(game);self.assertEqual(bot.step(),"rest");self.assertGreater(game.energy,10)
    def test_bot_restarts_after_victory(self):
        game=MockGameAdapter();game.connect();game.completed=True;game.distance=100;bot=BotEngine(game);self.assertEqual(bot.step(),"restart");self.assertFalse(game.completed);self.assertEqual(game.distance,0)

class RecoveryTests(unittest.TestCase):
    def test_watchdog_recovers_stopped_stream(self):
        tmp=tempfile.TemporaryDirectory();core=LiveLoopCore(Path(tmp.name));core.config["watchdog"]["interval_ms"]=20;core.watchdog.interval=.02;core.start();core.stream.stop();time.sleep(.12);self.assertTrue(core.stream.running);core.stop();tmp.cleanup()
    def test_invalid_state_transition_is_rejected(self):
        tmp=tempfile.TemporaryDirectory();core=LiveLoopCore(Path(tmp.name))
        with self.assertRaises(ValueError):core.pause()
        tmp.cleanup()

class ConfigurationTests(unittest.TestCase):
    def test_rejects_invalid_priority(self):
        config={"game":{},"stream":{},"bot":{"interval_ms":100},"gifts":{"Rose":{"action":"run","priority":999}},"overlay":{},"watchdog":{"interval_ms":100}}
        with self.assertRaises(ValueError):ProfileManager.validate(config)
    def test_settings_roundtrip(self):
        tmp=tempfile.TemporaryDirectory();core=LiveLoopCore(Path(tmp.name));core.db.set_setting("test",{"enabled":True});self.assertEqual(core.db.get_setting("test"),{"enabled":True});tmp.cleanup()
    def test_consistent_database_backup(self):
        tmp=tempfile.TemporaryDirectory();root=Path(tmp.name);core=LiveLoopCore(root/"data");core.db.set_setting("backup_test",123);backup=core.db.backup_to(root/"backup.db");from liveloop.database import Database;copy=Database(backup);self.assertEqual(copy.get_setting("backup_test"),123);tmp.cleanup()
    def test_windows_secret_roundtrip(self):
        import sys
        if sys.platform!="win32":self.skipTest("DPAPI disponível apenas no Windows")
        tmp=tempfile.TemporaryDirectory();store=SecretStore(Path(tmp.name));store.set("obs_password","private-value");self.assertEqual(store.get("obs_password"),"private-value");self.assertNotIn(b"private-value",(Path(tmp.name)/"obs_password.secret").read_bytes());tmp.cleanup()
    def test_multiple_profiles_create_and_activate(self):
        tmp=tempfile.TemporaryDirectory();core=LiveLoopCore(Path(tmp.name));new_id=core.profiles.create("OBS profile",core.config);self.assertEqual(len(core.profiles.list()),2);core.db.set_setting("active_profile_id",new_id);reloaded=LiveLoopCore(Path(tmp.name));self.assertEqual(reloaded.profile_id,new_id);tmp.cleanup()
    def test_legacy_demo_profile_is_migrated_to_public_simulator(self):
        legacy=ProfileManager.local_studio_config(Path("C:/LiveLoop"))
        legacy.pop("schema_version");legacy["game"]={"adapter":"bridge","process":{"executable":"Godot.exe","cwd":"C:/LiveLoop/game/liveloop-platformer","args":[]}}
        upgraded,changed=ProfileManager.upgrade(legacy);self.assertTrue(changed);self.assertEqual(upgraded["schema_version"],2);self.assertEqual(upgraded["game"]["adapter"],"mock");self.assertEqual(upgraded["game"]["target_status"],"awaiting_game")

if __name__ == "__main__":unittest.main()

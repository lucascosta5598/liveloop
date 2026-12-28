import concurrent.futures, time, unittest
from liveloop.adapters import MockGameAdapter
from liveloop.domain import GiftEvent
from liveloop.engines import GiftEngine

class LoadTests(unittest.TestCase):
    def test_concurrent_gifts_are_not_lost(self):
        game=MockGameAdapter();game.connect();results=[];engine=GiftEngine({"Gift":{"action":"boost","priority":20,"cooldown_ms":0}},game,lambda event,outcome,*rest:results.append((event.event_id,outcome)),dedupe_limit=5000);engine.start()
        try:
            events=[GiftEvent("Gift",event_id=f"evt-{i}") for i in range(1000)]
            with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:list(pool.map(engine.accept,events))
            deadline=time.time()+5
            while engine.queue_size and time.time()<deadline:time.sleep(.01)
            executed={event_id for event_id,outcome in results if outcome=="executed"};self.assertEqual(len(executed),1000);self.assertEqual(engine.queue_size,0)
        finally:engine.stop()
    def test_duplicate_storm_executes_once(self):
        game=MockGameAdapter();game.connect();engine=GiftEngine({"Gift":{"action":"boost","priority":20,"cooldown_ms":0}},game);event=GiftEvent("Gift",event_id="same")
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:outcomes=list(pool.map(lambda _:engine.accept(event),range(200)))
        self.assertEqual(outcomes.count("queued"),1);self.assertEqual(outcomes.count("duplicate"),199)

if __name__=="__main__":unittest.main()

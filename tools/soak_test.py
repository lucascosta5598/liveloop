from __future__ import annotations
import argparse, json, tempfile, time
from pathlib import Path
from liveloop.core import LiveLoopCore
from liveloop.domain import SessionState

def run(duration:float,rate:int):
    with tempfile.TemporaryDirectory() as directory:
        core=LiveLoopCore(Path(directory));core.gifts.mappings["Rose"]["cooldown_ms"]=0;core.bot.interval=.01;core.watchdog.interval=.05;core.start();sent=0;started=time.monotonic();next_event=started
        while time.monotonic()-started<duration:
            now=time.monotonic()
            if now>=next_event:
                core.simulate("Rose",f"viewer-{sent%50}",event_id=f"soak-{sent}");sent+=1;next_event+=1/rate
            else:time.sleep(min(.002,next_event-now))
        deadline=time.monotonic()+10
        while core.gifts.queue_size and time.monotonic()<deadline:time.sleep(.01)
        snapshot=core.game.snapshot();core.stop();executed=core.db.query("SELECT COUNT(*) n FROM gift_events WHERE outcome='executed'")[0]["n"];failed=core.db.query("SELECT COUNT(*) n FROM gift_events WHERE outcome='failed'")[0]["n"]
        result={"duration_seconds":duration,"rate_per_second":rate,"sent":sent,"executed":executed,"failed":failed,"queue_remaining":core.gifts.queue_size,"bot_ticks":snapshot["tick"],"game_deaths":snapshot["deaths"],"final_state":core.state.value}
        if sent<duration*rate*.95:raise RuntimeError("Vazão abaixo de 95% da meta: "+json.dumps(result))
        if executed!=sent or failed or core.gifts.queue_size or core.state is not SessionState.COMPLETED:raise RuntimeError(json.dumps(result))
        return result

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--duration",type=float,default=60);parser.add_argument("--rate",type=int,default=100);args=parser.parse_args();print(json.dumps(run(args.duration,args.rate),indent=2))

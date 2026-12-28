"""Run a deterministic, TikTok-free stress simulation of the snake robot."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from liveloop.snake_robot import SnakeGift, SnakeRobot


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticks", type=int, default=100_000)
    parser.add_argument("--gift-every", type=int, default=503)
    parser.add_argument("--seed", type=int, default=20260826)
    args = parser.parse_args()
    robot = SnakeRobot(seed=args.seed)
    gifts = ("Rose", "Heart Me", "Doughnut")
    for tick in range(args.ticks):
        if args.gift_every > 0 and tick % args.gift_every == 0:
            index = (tick // args.gift_every) % len(gifts)
            robot.submit_gift(
                SnakeGift(
                    gifts[index],
                    sender=f"sim_viewer_{tick}",
                    event_id=f"sim-{tick}",
                    profile_image_url=f"sim://profile/{tick}",
                )
            )
        robot.tick()
        if robot.completed:
            break
    print(json.dumps(robot.snapshot(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

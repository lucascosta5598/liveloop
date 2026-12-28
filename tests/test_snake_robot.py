import unittest

from liveloop.snake_robot import (
    Cell,
    SnakeGift,
    SnakeRobot,
    horizontal_safe_route,
    organic_coil_route,
    vertical_safe_route,
)


class RouteTests(unittest.TestCase):
    def test_both_routes_are_closed_hamiltonian_cycles(self):
        for route in (horizontal_safe_route(16, 16), vertical_safe_route(16, 16)):
            route.validate(16, 16)
            self.assertEqual(len(route.cells), 256)
            self.assertEqual(len(set(route.cells)), 256)
            self.assertNotEqual(route.cells[0], route.cells[-1])

    def test_invalid_odd_board_is_rejected(self):
        with self.assertRaises(ValueError):
            SnakeRobot(15, 16)

    def test_organic_route_is_dense_irregular_and_still_hamiltonian(self):
        route = organic_coil_route(16, 16, seed=20260828)
        route.validate(16, 16)
        turns = 0
        for index, current in enumerate(route.cells):
            previous = route.cells[index - 1]
            following = route.cells[(index + 1) % len(route.cells)]
            incoming = (current.x - previous.x, current.y - previous.y)
            outgoing = (following.x - current.x, following.y - current.y)
            turns += incoming != outgoing
        self.assertGreaterEqual(turns, 80)
        self.assertNotEqual(route.cells, horizontal_safe_route(16, 16).cells)
        self.assertNotEqual(route.cells, vertical_safe_route(16, 16).cells)


class SnakeRobotTests(unittest.TestCase):
    def test_elapsed_route_length_never_restarts_or_replaces_the_snake(self):
        robot = SnakeRobot(8, 8)
        robot_identity = id(robot)
        self.assertEqual(robot.route.name, "organic-coil-a")
        for _ in range(64):
            robot.tick()
        self.assertEqual(robot.route.name, "organic-coil-a")
        self.assertEqual(robot.completed_cycles, 0)
        self.assertFalse(robot.completed)
        self.assertEqual(id(robot), robot_identity)
        self.assertFalse(
            any(event.kind in ("route_changed", "cycle_completed") for event in robot.drain_events())
        )

    def test_same_snake_fills_every_cell_and_stays_visible_after_completion(self):
        robot = SnakeRobot(6, 6, initial_length=4, seed=1)
        for _ in range(50_000):
            robot.tick()
            if robot.completed:
                break
        self.assertTrue(robot.completed)
        self.assertEqual(robot.completed_cycles, 1)
        self.assertEqual(len(robot.body), 36)
        self.assertEqual(len(set(robot.body)), 36)
        self.assertEqual(set(robot.body), set(robot.route.cells))
        self.assertEqual(robot.snapshot()["remaining_cells"], 0)
        self.assertEqual(len(robot.apples), 0)
        completed = [event for event in robot.drain_events() if event.kind == "board_completed"]
        self.assertEqual(len(completed), 1)
        frozen_body = robot.body
        frozen_state = robot.snapshot()
        for _ in range(100):
            self.assertEqual(robot.tick(), ())
        self.assertEqual(robot.body, frozen_body)
        self.assertEqual(robot.snapshot(), frozen_state)
        self.assertEqual(robot.submit_gift(SnakeGift("Rose", event_id="after-win")), "completed")

    def test_smart_mode_varies_from_the_static_route(self):
        robot = SnakeRobot(8, 8, seed=12)
        previous_step = robot.snapshot()["route_step"]
        advances = []
        for _ in range(20):
            robot.tick()
            current_step = robot.snapshot()["route_step"]
            advances.append((current_step - previous_step) % len(robot.route.cells))
            previous_step = current_step
        self.assertTrue(any(advance > 1 for advance in advances))
        self.assertEqual(robot.snapshot()["strategy"], "smart")

    def test_strategy_changes_repeatedly_without_changing_the_safety_route(self):
        robot = SnakeRobot(16, 16, seed=314159)
        original_route = robot.route.cells
        modes = {robot.snapshot()["strategy_mode_key"]}
        change_events = []
        for _ in range(1_200):
            events = robot.tick()
            modes.add(robot.snapshot()["strategy_mode_key"])
            change_events.extend(event for event in events if event.kind == "strategy_changed")
        self.assertGreaterEqual(len(modes), 3)
        self.assertGreaterEqual(len(change_events), 12)
        self.assertEqual(robot.route.cells, original_route)
        self.assertEqual(robot.snapshot()["collisions"], 0)
        self.assertEqual(robot.snapshot()["strategy_switches"], len(change_events))

    def test_gifts_create_1_10_and_30_apples(self):
        robot = SnakeRobot()
        gifts = (
            SnakeGift("Rose", "one", event_id="one"),
            SnakeGift("Heart Me", "ten", event_id="ten"),
            SnakeGift("Doughnut", "thirty", event_id="thirty"),
        )
        for gift in gifts:
            self.assertEqual(robot.submit_gift(gift), "queued")
        self.assertEqual(robot.process_gifts(), 3)
        self.assertEqual(len(robot.apples), 41)
        received = [event for event in robot.drain_events() if event.kind == "gift_received"]
        self.assertEqual(sorted(event.data["apples"] for event in received), [1, 10, 30])
        self.assertTrue(all(event.data["sound_key"] for event in received))

    def test_idle_game_spawns_one_small_growth_apple_at_a_time(self):
        robot = SnakeRobot(8, 8, initial_length=4, reset_apple_count=0, seed=4)
        self.assertEqual(robot.snapshot()["active_apples"], 0)
        first_events = robot.tick()
        self.assertEqual(len(robot.apples), 1)
        self.assertEqual(next(iter(robot.apples.values())).growth, 1)
        self.assertTrue(any(event.kind == "apple_spawned" for event in first_events))
        for _ in range(200):
            robot.tick()
        self.assertGreaterEqual(robot.snapshot()["ambient_apples_spawned"], 2)
        self.assertLessEqual(robot.snapshot()["active_apples"], 1)

    def test_snake_grows_only_when_it_eats_an_apple(self):
        robot = SnakeRobot(8, 8, initial_length=4, seed=2)
        robot.submit_gift(SnakeGift("Rose", "alice", event_id="rose"))
        robot.process_gifts()
        self.assertEqual(len(robot.body), 4)
        for _ in range(64):
            before = len(robot.body)
            events = robot.tick()
            eaten = [event for event in events if event.kind == "apple_eaten"]
            if eaten:
                self.assertEqual(len(robot.body), before + 1)
                self.assertEqual(eaten[0].data["sender"], "alice")
                self.assertEqual(eaten[0].data["growth"], 1)
                break
        else:
            self.fail("The snake did not eat the spawned apple in one complete route")

    def test_mid_game_requires_twenty_apples_for_one_segment(self):
        robot = SnakeRobot(8, 8, initial_length=24, seed=5)
        robot.submit_gift(
            SnakeGift("Heart Me", "mid-viewer", quantity=2, event_id="mid-growth")
        )
        eaten = []
        for _ in range(10_000):
            eaten.extend(event for event in robot.tick() if event.kind == "apple_eaten")
            if len(eaten) >= 20:
                break
        self.assertEqual(len(eaten), 20)
        self.assertEqual(len(robot.body), 25)
        self.assertTrue(all(event.data["growth_value"] == 0.05 for event in eaten))
        self.assertEqual(sum(event.data["growth"] for event in eaten), 1)
        self.assertEqual(robot.snapshot()["growth_progress_percent"], 0)
        self.assertEqual(robot.snapshot()["movement_phase"], "labirinto tenso")

    def test_large_snake_requires_twenty_five_apples_for_one_segment(self):
        robot = SnakeRobot(8, 8, initial_length=45, seed=8)
        robot.submit_gift(SnakeGift("Doughnut", "late-viewer", event_id="late-growth"))
        eaten = []
        for _ in range(10_000):
            eaten.extend(event for event in robot.tick() if event.kind == "apple_eaten")
            if len(eaten) >= 25:
                break
        self.assertEqual(len(eaten), 25)
        self.assertEqual(len(robot.body), 46)
        self.assertTrue(all(event.data["growth_value"] == 0.04 for event in eaten))
        self.assertEqual(sum(event.data["growth"] for event in eaten), 1)
        self.assertEqual(robot.snapshot()["growth_progress_percent"], 0)
        self.assertEqual(robot.snapshot()["movement_phase"], "aparente sem saída")
        self.assertGreaterEqual(robot.snapshot()["visual_risk_percent"], 65)

    def test_duplicate_gift_is_never_counted_twice(self):
        robot = SnakeRobot()
        gift = SnakeGift("Doughnut", event_id="same")
        self.assertEqual(robot.submit_gift(gift), "queued")
        self.assertEqual(robot.submit_gift(gift), "duplicate")
        robot.process_gifts()
        self.assertEqual(len(robot.apples), 30)
        self.assertEqual(robot.snapshot()["duplicate_gifts"], 1)

    def test_profile_is_carried_to_eaten_event_for_billboard(self):
        robot = SnakeRobot(8, 8, seed=4)
        robot.submit_gift(
            SnakeGift(
                "Rose",
                "viewer_42",
                event_id="profile",
                profile_image_url="https://example.test/avatar.jpg",
            )
        )
        for _ in range(64):
            events = robot.tick()
            eaten = [event for event in events if event.kind == "apple_eaten"]
            if eaten:
                self.assertEqual(eaten[0].data["sender"], "viewer_42")
                self.assertEqual(
                    eaten[0].data["profile_image_url"],
                    "https://example.test/avatar.jpg",
                )
                return
        self.fail("Expected an apple_eaten event")

    def test_priority_is_processed_before_arrival_order(self):
        robot = SnakeRobot()
        robot.submit_gift(SnakeGift("Rose", event_id="low"))
        robot.submit_gift(SnakeGift("Doughnut", event_id="high"))
        robot.process_gifts(max_events=1)
        event = next(event for event in robot.drain_events() if event.kind == "gift_received")
        self.assertEqual(event.data["event_id"], "high")

    def test_long_deterministic_soak_has_zero_collisions(self):
        robot = SnakeRobot(8, 8, initial_length=4, seed=9)
        for tick in range(50_000):
            if tick % 503 == 0:
                robot.submit_gift(SnakeGift("Rose", f"viewer-{tick}", event_id=f"gift-{tick}"))
            robot.tick()
            if robot.completed:
                break
        state = robot.snapshot()
        self.assertEqual(state["collisions"], 0)
        self.assertTrue(state["completed"])
        self.assertEqual(state["completed_cycles"], 1)
        self.assertEqual(state["remaining_cells"], 0)
        self.assertEqual(len(set(robot.body)), len(robot.body))

    def test_same_seed_replays_identically(self):
        first = SnakeRobot(8, 8, seed=77)
        second = SnakeRobot(8, 8, seed=77)
        for robot in (first, second):
            robot.submit_gift(SnakeGift("Heart Me", "replay", event_id="replay"))
            robot.process_gifts()
        self.assertEqual(set(first.apples), set(second.apples))
        for _ in range(200):
            first.tick()
            second.tick()
        self.assertEqual(first.snapshot(), second.snapshot())


if __name__ == "__main__":
    unittest.main()

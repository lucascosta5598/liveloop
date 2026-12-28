from __future__ import annotations

import heapq
import itertools
import random
from collections import OrderedDict, deque
from dataclasses import asdict, dataclass, field
from typing import Iterable
from uuid import uuid4


@dataclass(frozen=True, slots=True, order=True)
class Cell:
    x: int
    y: int


@dataclass(frozen=True, slots=True)
class SnakeRoute:
    """A closed route where every cell is visited exactly once."""

    name: str
    cells: tuple[Cell, ...]

    def validate(self, width: int, height: int) -> None:
        expected = width * height
        if len(self.cells) != expected:
            raise ValueError(f"Route {self.name!r} has {len(self.cells)} cells; expected {expected}")
        if len(set(self.cells)) != expected:
            raise ValueError(f"Route {self.name!r} contains repeated cells")
        if any(not (0 <= cell.x < width and 0 <= cell.y < height) for cell in self.cells):
            raise ValueError(f"Route {self.name!r} leaves the board")
        closed = self.cells + self.cells[:1]
        for current, following in zip(closed, closed[1:]):
            if abs(current.x - following.x) + abs(current.y - following.y) != 1:
                raise ValueError(
                    f"Route {self.name!r} is discontinuous between {current} and {following}"
                )


def horizontal_safe_route(width: int, height: int) -> SnakeRoute:
    """Hamiltonian cycle with horizontal lanes and a protected return corridor."""

    if width < 2 or height < 2 or height % 2:
        raise ValueError("Horizontal route requires an even height of at least 2")
    cells = [Cell(x, 0) for x in range(width)]
    for y in range(1, height):
        xs = range(width - 1, 0, -1) if y % 2 else range(1, width)
        cells.extend(Cell(x, y) for x in xs)
    cells.extend(Cell(0, y) for y in range(height - 1, 0, -1))
    route = SnakeRoute("horizontal", tuple(cells))
    route.validate(width, height)
    return route


def vertical_safe_route(width: int, height: int) -> SnakeRoute:
    """The independent vertical version of the protected-corridor cycle."""

    if width < 2 or height < 2 or width % 2:
        raise ValueError("Vertical route requires an even width of at least 2")
    transposed = horizontal_safe_route(height, width)
    route = SnakeRoute("vertical", tuple(Cell(cell.y, cell.x) for cell in transposed.cells))
    route.validate(width, height)
    return route


def organic_coil_route(width: int, height: int, seed: int, name: str = "organic-coil") -> SnakeRoute:
    """Build a dense, maze-like Hamiltonian cycle with many irregular turns.

    Every 2x2 block starts as a tiny closed cycle. A randomized depth-first maze
    joins those cycles along a spanning tree, producing one continuous route that
    visits every fine-grid cell exactly once. The result looks tangled instead of
    like horizontal scan lines, while still retaining the mathematical safety
    property needed by the robot.
    """

    if width < 4 or height < 4 or width % 2 or height % 2:
        raise ValueError("Organic coil requires even dimensions of at least 4x4")
    rng = random.Random(seed)
    block_width, block_height = width // 2, height // 2
    graph: dict[Cell, set[Cell]] = {
        Cell(x, y): set() for y in range(height) for x in range(width)
    }

    def connect(first: Cell, second: Cell) -> None:
        graph[first].add(second)
        graph[second].add(first)

    def disconnect(first: Cell, second: Cell) -> None:
        graph[first].remove(second)
        graph[second].remove(first)

    for block_y in range(block_height):
        for block_x in range(block_width):
            left, top = block_x * 2, block_y * 2
            top_left = Cell(left, top)
            top_right = Cell(left + 1, top)
            bottom_right = Cell(left + 1, top + 1)
            bottom_left = Cell(left, top + 1)
            connect(top_left, top_right)
            connect(top_right, bottom_right)
            connect(bottom_right, bottom_left)
            connect(bottom_left, top_left)

    visited = {(0, 0)}
    frontier = [
        ((0, 0), (dx, dy))
        for dx, dy in ((1, 0), (0, 1))
        if dx < block_width and dy < block_height
    ]
    tree_edges: list[tuple[tuple[int, int], tuple[int, int]]] = []
    while frontier:
        edge_index = rng.randrange(len(frontier))
        first, following = frontier.pop(edge_index)
        if following in visited:
            continue
        visited.add(following)
        tree_edges.append((first, following))
        block_x, block_y = following
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            neighbor = (block_x + dx, block_y + dy)
            if (
                0 <= neighbor[0] < block_width
                and 0 <= neighbor[1] < block_height
                and neighbor not in visited
            ):
                frontier.append((following, neighbor))

    for first, second in tree_edges:
        first_x, first_y = first
        second_x, second_y = second
        if first_y == second_y:
            left_x, right_x = sorted((first_x, second_x))
            top = first_y * 2
            left_top = Cell(left_x * 2 + 1, top)
            left_bottom = Cell(left_x * 2 + 1, top + 1)
            right_top = Cell(right_x * 2, top)
            right_bottom = Cell(right_x * 2, top + 1)
            disconnect(left_top, left_bottom)
            disconnect(right_top, right_bottom)
            connect(left_top, right_top)
            connect(left_bottom, right_bottom)
        else:
            top_y, bottom_y = sorted((first_y, second_y))
            left = first_x * 2
            top_left = Cell(left, top_y * 2 + 1)
            top_right = Cell(left + 1, top_y * 2 + 1)
            bottom_left = Cell(left, bottom_y * 2)
            bottom_right = Cell(left + 1, bottom_y * 2)
            disconnect(top_left, top_right)
            disconnect(bottom_left, bottom_right)
            connect(top_left, bottom_left)
            connect(top_right, bottom_right)

    if any(len(neighbors) != 2 for neighbors in graph.values()):
        raise AssertionError("Organic route graph must have degree two at every cell")
    start = Cell(0, 0)
    cells: list[Cell] = []
    previous: Cell | None = None
    current = start
    while True:
        cells.append(current)
        choices = sorted(
            (candidate for candidate in graph[current] if candidate != previous),
            key=lambda cell: (cell.y, cell.x),
        )
        following = choices[0]
        if following == start:
            break
        previous, current = current, following
        if len(cells) > width * height:
            raise AssertionError("Organic route did not close")
    route = SnakeRoute(name, tuple(cells))
    route.validate(width, height)
    return route


@dataclass(frozen=True, slots=True)
class SnakeGiftRule:
    apples: int
    priority: int
    sound_key: str


DEFAULT_SNAKE_GIFTS: dict[str, SnakeGiftRule] = {
    "Rose": SnakeGiftRule(apples=1, priority=10, sound_key="gift_1_apple"),
    "Heart Me": SnakeGiftRule(apples=10, priority=20, sound_key="gift_10_apples"),
    "Doughnut": SnakeGiftRule(apples=30, priority=30, sound_key="gift_30_apples"),
}


STRATEGY_LABELS = {
    "apple-hunt": "caça direta",
    "tight-coil": "enrolamento denso",
    "safe-feint": "finta segura",
    "explore": "exploração calculada",
    "cycle": "circuito de segurança",
}


@dataclass(frozen=True, slots=True)
class SnakeGift:
    gift_name: str
    sender: str = "viewer"
    quantity: int = 1
    event_id: str = field(default_factory=lambda: str(uuid4()))
    profile_image_url: str = ""


@dataclass(frozen=True, slots=True)
class Apple:
    apple_id: str
    sender: str
    gift_name: str
    source_event_id: str
    profile_image_url: str = ""
    growth: int = 1


@dataclass(frozen=True, slots=True)
class RobotEvent:
    kind: str
    data: dict


class SnakeRobot:
    """Safe snake controller with a randomized apple-seeking strategy.

    The controller does not inspect pixels or guess a direction. It owns the board
    state, searches for reachable apples and evaluates every candidate move before
    taking it. A move is accepted only when the resulting head can still reach the
    tail; if the preferred apple move is unsafe, a randomized safe escape is used.
    The validated Hamiltonian route remains as the hard fallback. A round ends
    only when the same snake occupies every board cell; elapsed moves never reset
    or replace it. ``strategy="cycle"`` is retained for deterministic regression
    tests.
    """

    def __init__(
        self,
        width: int = 16,
        height: int = 16,
        initial_length: int = 5,
        seed: int = 20260826,
        strategy: str = "smart",
        reset_apple_count: int = 0,
        full_growth_until: float = 0.35,
        late_growth_from: float = 0.70,
        mid_growth_rate: float = 0.05,
        late_growth_rate: float = 0.04,
        routes: Iterable[SnakeRoute] | None = None,
        gift_rules: dict[str, SnakeGiftRule] | None = None,
    ):
        if width < 4 or height < 4 or width % 2 or height % 2:
            raise ValueError("The safe simulator requires even dimensions of at least 4x4")
        if not 2 <= initial_length < width * height:
            raise ValueError("initial_length must be between 2 and board capacity - 1")
        if strategy not in ("smart", "cycle"):
            raise ValueError("strategy must be 'smart' or 'cycle'")
        if reset_apple_count < 0:
            raise ValueError("reset_apple_count cannot be negative")
        if not 0 < full_growth_until < late_growth_from < 1:
            raise ValueError("Growth thresholds must satisfy 0 < full < late < 1")
        if not 0 < late_growth_rate <= mid_growth_rate <= 1:
            raise ValueError("Growth rates must satisfy 0 < late <= mid <= 1")
        self.width = width
        self.height = height
        self.initial_length = initial_length
        self.strategy = strategy
        self.reset_apple_count = reset_apple_count
        self.full_growth_until = full_growth_until
        self.late_growth_from = late_growth_from
        self.mid_growth_rate = mid_growth_rate
        self.late_growth_rate = late_growth_rate
        self.routes = tuple(
            routes
            or (
                organic_coil_route(width, height, seed ^ 0x51A7, "organic-coil-a"),
                organic_coil_route(width, height, seed ^ 0xA17C, "organic-coil-b"),
            )
        )
        if len(self.routes) != 2:
            raise ValueError("Exactly two validated safety routes are required")
        for route in self.routes:
            route.validate(width, height)
        if self.routes[0].cells == self.routes[1].cells:
            raise ValueError("The two routes must be different")

        self.gift_rules = gift_rules or DEFAULT_SNAKE_GIFTS.copy()
        self._route_cell_sets = tuple(frozenset(route.cells) for route in self.routes)
        self._route_indexes = tuple(
            {cell: index for index, cell in enumerate(route.cells)} for route in self.routes
        )
        self._route_turns = tuple(
            sum(
                (
                    current.x - route.cells[index - 1].x,
                    current.y - route.cells[index - 1].y,
                )
                != (
                    route.cells[(index + 1) % len(route.cells)].x - current.x,
                    route.cells[(index + 1) % len(route.cells)].y - current.y,
                )
                for index, current in enumerate(route.cells)
            )
            for route in self.routes
        )
        self._rng = random.Random(seed)
        self._route_index = 0
        self._route_step = 0
        self._body: deque[Cell] = deque()
        self._reset_body(initial_length)
        self._apples: dict[Cell, Apple] = {}
        self._pending_apples: deque[Apple] = deque()
        self._gift_queue: list[tuple[int, int, SnakeGift, SnakeGiftRule]] = []
        self._gift_counter = itertools.count()
        self._seen_events: OrderedDict[str, None] = OrderedDict()
        self._events: deque[RobotEvent] = deque(maxlen=10_000)
        self._tick_events: list[RobotEvent] | None = None
        self.total_ticks = 0
        self.completed_cycles = 0
        self.completed = False
        self.growth_progress = 0.0
        self.apples_eaten = 0
        self.growth_apples_eaten = 0
        self.gifts_accepted = 0
        self.duplicate_gifts = 0
        self.collisions = 0
        self.ambient_apples_spawned = 0
        self._strategy_mode = (
            self._rng.choice(("apple-hunt", "safe-feint", "explore"))
            if strategy == "smart"
            else "cycle"
        )
        self._strategy_ticks_remaining = self._rng.randint(38, 82)
        self.strategy_switches = 0
        self.assert_invariants()

    @property
    def route(self) -> SnakeRoute:
        return self.routes[self._route_index]

    @property
    def body(self) -> tuple[Cell, ...]:
        return tuple(self._body)

    @property
    def apples(self) -> dict[Cell, Apple]:
        return dict(self._apples)

    @property
    def pending_apple_count(self) -> int:
        return len(self._pending_apples)

    @property
    def gift_queue_size(self) -> int:
        return len(self._gift_queue)

    def _reset_body(self, length: int) -> None:
        route = self.route.cells
        self._body = deque(route[-offset % len(route)] for offset in range(length))

    def submit_gift(self, gift: SnakeGift) -> str:
        if gift.quantity < 1:
            raise ValueError("Gift quantity must be positive")
        if self.completed:
            return "completed"
        if gift.event_id in self._seen_events:
            self.duplicate_gifts += 1
            return "duplicate"
        rule = self.gift_rules.get(gift.gift_name)
        if rule is None:
            return "unmapped"
        self._seen_events[gift.event_id] = None
        while len(self._seen_events) > 10_000:
            self._seen_events.popitem(last=False)
        heapq.heappush(
            self._gift_queue,
            (-rule.priority, next(self._gift_counter), gift, rule),
        )
        self.gifts_accepted += 1
        return "queued"

    def process_gifts(self, max_events: int | None = None) -> int:
        if self.completed:
            return 0
        processed = 0
        while self._gift_queue and (max_events is None or processed < max_events):
            _, _, gift, rule = heapq.heappop(self._gift_queue)
            apple_count = rule.apples * gift.quantity
            for _ in range(apple_count):
                self._pending_apples.append(
                    Apple(
                        apple_id=str(uuid4()),
                        sender=gift.sender,
                        gift_name=gift.gift_name,
                        source_event_id=gift.event_id,
                        profile_image_url=gift.profile_image_url,
                        growth=1,
                    )
                )
            self._emit(
                "gift_received",
                event_id=gift.event_id,
                gift_name=gift.gift_name,
                sender=gift.sender,
                apples=apple_count,
                sound_key=rule.sound_key,
                profile_image_url=gift.profile_image_url,
            )
            processed += 1
        self._place_pending_apples()
        return processed

    def _place_pending_apples(self) -> None:
        occupied = set(self._body) | set(self._apples)
        free = [cell for cell in self.route.cells if cell not in occupied]
        self._rng.shuffle(free)
        while free and self._pending_apples:
            self._apples[free.pop()] = self._pending_apples.popleft()

    def _ensure_ambient_apple(self) -> None:
        """Keep the game moving with one small-growth apple when idle."""

        if self.completed or self._apples or self._pending_apples or self._gift_queue:
            return
        occupied = set(self._body)
        free = [cell for cell in self.route.cells if cell not in occupied]
        if not free:
            return
        self._rng.shuffle(free)
        self.ambient_apples_spawned += 1
        apple = Apple(
            apple_id=f"ambient-{self.ambient_apples_spawned}",
            sender="system",
            gift_name="Ambient apple",
            source_event_id=f"ambient-{self.ambient_apples_spawned}",
            growth=1,
        )
        self._apples[free[0]] = apple
        self._emit("apple_spawned", apple_id=apple.apple_id, growth=apple.growth, source="ambient")

    def _neighbors(self, cell: Cell) -> list[Cell]:
        candidates = [
            Cell(cell.x + 1, cell.y),
            Cell(cell.x - 1, cell.y),
            Cell(cell.x, cell.y + 1),
            Cell(cell.x, cell.y - 1),
        ]
        return [candidate for candidate in candidates if 0 <= candidate.x < self.width and 0 <= candidate.y < self.height]

    def _project_body(self, next_head: Cell, growing: bool) -> tuple[Cell, ...] | None:
        if abs(next_head.x - self._body[0].x) + abs(next_head.y - self._body[0].y) != 1:
            return None
        tail = self._body[-1]
        if next_head in self._body and not (not growing and next_head == tail):
            return None
        projected = [next_head, *self._body]
        if not growing:
            projected.pop()
        if len(set(projected)) != len(projected):
            return None
        return tuple(projected)

    def _growth_rate(self) -> float:
        occupancy = len(self._body) / (self.width * self.height)
        if occupancy < self.full_growth_until:
            return 1.0
        if occupancy < self.late_growth_from:
            return self.mid_growth_rate
        return self.late_growth_rate

    def _apple_growth_value(self, apple: Apple | None) -> float:
        if apple is None or apple.growth <= 0:
            return 0.0
        return float(apple.growth) * self._growth_rate()

    def _apple_will_grow(self, apple: Apple | None) -> bool:
        growth_value = self._apple_growth_value(apple)
        return growth_value > 0 and self.growth_progress + growth_value >= 1.0 - 1e-9

    def _movement_phase(self) -> str:
        occupancy = len(self._body) / (self.width * self.height)
        if occupancy < self.full_growth_until:
            return "caça rápida"
        if occupancy < self.late_growth_from:
            return "labirinto tenso"
        return "aparente sem saída"

    def _visual_risk_percent(self) -> int:
        """Estimate how dangerous the current position looks to a spectator."""

        capacity = self.width * self.height
        occupancy = len(self._body) / capacity
        head = self._body[0]
        nearby_body = set(tuple(self._body)[2:])
        body_pressure = sum(candidate in nearby_body for candidate in self._neighbors(head))
        head_index = self._route_indexes[self._route_index][head]
        upcoming = [
            self.route.cells[(head_index + offset) % capacity]
            for offset in range(0, 7)
        ]
        upcoming_turns = sum(
            (
                upcoming[index].x - upcoming[index - 1].x,
                upcoming[index].y - upcoming[index - 1].y,
            )
            != (
                upcoming[index + 1].x - upcoming[index].x,
                upcoming[index + 1].y - upcoming[index].y,
            )
            for index in range(1, len(upcoming) - 1)
        )
        apparent_risk = 12 + occupancy * 58 + body_pressure * 12 + upcoming_turns * 4
        return min(99, max(0, round(apparent_risk)))

    def _strategy_choices(self) -> tuple[str, ...]:
        """Return modes that suit the snake's current occupancy.

        Early play can chase and explore more freely. As the board fills, every
        mode keeps the body ordered on the safety cycle, but dense coiling and
        controlled feints become more common.
        """

        occupancy = len(self._body) / (self.width * self.height)
        if occupancy < self.full_growth_until:
            return ("apple-hunt", "safe-feint", "explore")
        if occupancy < self.late_growth_from:
            return ("tight-coil", "apple-hunt", "safe-feint", "explore")
        return ("tight-coil", "tight-coil", "safe-feint", "apple-hunt")

    def _advance_strategy_clock(self) -> None:
        if self.strategy != "smart":
            return
        self._strategy_ticks_remaining -= 1
        if self._strategy_ticks_remaining > 0:
            return
        previous = self._strategy_mode
        choices = [mode for mode in self._strategy_choices() if mode != previous]
        self._strategy_mode = self._rng.choice(choices)
        occupancy = len(self._body) / (self.width * self.height)
        if occupancy < self.full_growth_until:
            duration = self._rng.randint(36, 88)
        elif occupancy < self.late_growth_from:
            duration = self._rng.randint(26, 64)
        else:
            duration = self._rng.randint(18, 46)
        self._strategy_ticks_remaining = duration
        self.strategy_switches += 1
        self._emit(
            "strategy_changed",
            previous=STRATEGY_LABELS[previous],
            current=STRATEGY_LABELS[self._strategy_mode],
            duration=duration,
            switches=self.strategy_switches,
        )

    def _choose_smart_move(self) -> Cell:
        """Choose a varied shortcut without ever overtaking the tail.

        Keeping the body ordered on the Hamiltonian safety cycle is stronger than
        merely checking that the tail is reachable for the current frame. It also
        guarantees that the final few empty cells remain collectable.
        """

        candidates = self._neighbors(self._body[0])
        self._rng.shuffle(candidates)
        indexes = self._route_indexes[self._route_index]
        capacity = len(self.route.cells)
        head_index = indexes[self._body[0]]
        tail_index = indexes[self._body[-1]]
        distance_to_tail = (tail_index - head_index) % capacity
        occupancy = len(self._body) / capacity
        safe: list[Cell] = []
        for candidate in candidates:
            distance = (indexes[candidate] - head_index) % capacity
            apple = self._apples.get(candidate)
            growing = self._apple_will_grow(apple)
            before_tail = 0 < distance < distance_to_tail
            entering_moving_tail = not growing and candidate == self._body[-1]
            if not (before_tail or entering_moving_tail):
                continue
            if self._project_body(candidate, growing) is not None:
                safe.append(candidate)
        if not safe:
            raise RuntimeError("Safety invariant failed: no ordered escape move exists")

        # All four modes obey the exact same ordered escape invariant above. The
        # mode changes only which safe option is preferred, so spectators see a
        # changing intent without turning the robot into unsafe randomness.
        route_next = self.route.cells[(head_index + 1) % capacity]
        if occupancy >= self.late_growth_from:
            coil_probability = {
                "tight-coil": 0.90,
                "apple-hunt": 0.68,
                "safe-feint": 0.42,
                "explore": 0.55,
            }[self._strategy_mode]
        elif occupancy >= self.full_growth_until:
            coil_probability = {
                "tight-coil": 0.84,
                "apple-hunt": 0.46,
                "safe-feint": 0.24,
                "explore": 0.34,
            }[self._strategy_mode]
        else:
            coil_probability = {
                "tight-coil": 0.58,
                "apple-hunt": 0.18,
                "safe-feint": 0.06,
                "explore": 0.22,
            }.get(self._strategy_mode, 0.18)
        if route_next in safe and self._rng.random() < coil_probability:
            return route_next

        forward_distance = {
            cell: (indexes[cell] - head_index) % capacity for cell in safe
        }

        if self._strategy_mode == "safe-feint" and len(safe) > 1:
            # The largest legal jump looks like a dangerous improvised escape,
            # while it still lands strictly before the tail on the safe cycle.
            farthest = max(forward_distance.values())
            dramatic = [cell for cell in safe if forward_distance[cell] == farthest]
            if self._rng.random() < 0.78:
                return self._rng.choice(dramatic)

        if self._strategy_mode == "explore" and len(safe) > 1:
            # Prefer cells bordered by the body. This visually enters crowded
            # pockets and creates the near-loss effect without closing the exit.
            occupied = set(self._body)
            pressure = {
                cell: sum(neighbor in occupied for neighbor in self._neighbors(cell))
                for cell in safe
            }
            highest_pressure = max(pressure.values())
            crowded = [cell for cell in safe if pressure[cell] == highest_pressure]
            if self._rng.random() < 0.68:
                return self._rng.choice(crowded)

        if self._strategy_mode == "tight-coil":
            shortest = min(forward_distance.values())
            compact = [cell for cell in safe if forward_distance[cell] == shortest]
            if self._rng.random() < 0.76:
                return self._rng.choice(compact)

        growth_targets = [cell for cell, apple in self._apples.items() if apple.growth > 0]
        targets = growth_targets or list(self._apples)
        if not targets or self._rng.random() >= 0.88:
            return self._rng.choice(safe)

        target = min(
            targets,
            key=lambda cell: (indexes[cell] - head_index) % capacity,
        )
        target_index = indexes[target]
        best_distance = min((target_index - indexes[cell]) % capacity for cell in safe)
        best = [
            cell
            for cell in safe
            if (target_index - indexes[cell]) % capacity == best_distance
        ]
        return self._rng.choice(best)

    def _choose_next_cell(self) -> Cell:
        if self.strategy == "cycle":
            return self.route.cells[(self._route_step + 1) % len(self.route.cells)]
        return self._choose_smart_move()

    def tick(self) -> tuple[RobotEvent, ...]:
        self._tick_events = []
        try:
            if self.completed:
                return ()
            self.process_gifts()
            self._ensure_ambient_apple()
            self._advance_strategy_clock()
            next_head = self._choose_next_cell()
            apple = self._apples.get(next_head)
            growth_value = self._apple_growth_value(apple)
            growing = self._apple_will_grow(apple)
            apple = self._apples.pop(next_head, None)
            projected = self._project_body(next_head, growing)
            if projected is None:
                self.collisions += 1
                self._emit("collision", cell=asdict(next_head))
                raise RuntimeError(f"Safety invariant failed: collision at {next_head}")
            self._body = deque(projected)
            if apple is not None:
                self.apples_eaten += 1
                self.growth_progress = round(self.growth_progress + growth_value, 10)
                if growing:
                    self.growth_apples_eaten += 1
                    self.growth_progress = round(max(0.0, self.growth_progress - 1.0), 10)
                self._emit(
                    "apple_eaten",
                    apple_id=apple.apple_id,
                    sender=apple.sender,
                    gift_name=apple.gift_name,
                    source_event_id=apple.source_event_id,
                    profile_image_url=apple.profile_image_url,
                    new_length=len(self._body),
                    growth=1 if growing else 0,
                    growth_value=growth_value,
                    growth_progress=self.growth_progress,
                    growth_rate_percent=round(self._growth_rate() * 100, 2),
                    movement_phase=self._movement_phase(),
                )

            self._route_step = self._route_indexes[self._route_index][next_head]
            self.total_ticks += 1
            if len(self._body) == self.width * self.height:
                self._complete_board()
            else:
                self._place_pending_apples()
            self.assert_invariants()
            return tuple(self._tick_events)
        finally:
            self._tick_events = None

    def _complete_board(self) -> None:
        """Freeze the winning snake in place without an automatic new round."""

        discarded_apples = len(self._apples) + len(self._pending_apples)
        self._apples.clear()
        self._pending_apples.clear()
        self._gift_queue.clear()
        self.completed = True
        self.completed_cycles += 1
        self._emit(
            "board_completed",
            completed_cycles=self.completed_cycles,
            final_length=len(self._body),
            occupied_cells=len(self._body),
            remaining_cells=0,
            discarded_apples=discarded_apples,
        )

    def _emit(self, kind: str, **data) -> None:
        event = RobotEvent(kind, data)
        self._events.append(event)
        if self._tick_events is not None:
            self._tick_events.append(event)

    def drain_events(self) -> tuple[RobotEvent, ...]:
        events = tuple(self._events)
        self._events.clear()
        return events

    def assert_invariants(self) -> None:
        if not self._body:
            raise AssertionError("Snake body cannot be empty")
        if len(set(self._body)) != len(self._body):
            raise AssertionError("Snake body intersects itself")
        if any(abs(current.x - following.x) + abs(current.y - following.y) != 1 for current, following in zip(self._body, tuple(self._body)[1:])):
            raise AssertionError("Snake body contains a non-adjacent segment")
        if len(self._body) > self.width * self.height:
            raise AssertionError("Snake is larger than the board")
        if any(cell not in self._route_cell_sets[self._route_index] for cell in self._body):
            raise AssertionError("Snake body left the route")
        if set(self._body) & set(self._apples):
            raise AssertionError("Apple spawned inside the snake")
        if len(self._apples) + len(self._body) > self.width * self.height:
            raise AssertionError("Board capacity exceeded")

    def snapshot(self) -> dict:
        return {
            "board": {"width": self.width, "height": self.height},
            "route": self.route.name,
            "route_turns": self._route_turns[self._route_index],
            "strategy": self.strategy,
            "strategy_mode": STRATEGY_LABELS[self._strategy_mode],
            "strategy_mode_key": self._strategy_mode,
            "strategy_ticks_remaining": self._strategy_ticks_remaining,
            "strategy_switches": self.strategy_switches,
            "route_step": self._route_step,
            "head": asdict(self._body[0]),
            "length": len(self._body),
            "capacity": self.width * self.height,
            "remaining_cells": self.width * self.height - len(self._body),
            "completed": self.completed,
            "occupancy_percent": round(len(self._body) / (self.width * self.height) * 100, 2),
            "growth_progress": self.growth_progress,
            "growth_progress_percent": round(self.growth_progress * 100, 2),
            "growth_rate_percent": round(self._growth_rate() * 100, 2),
            "movement_phase": self._movement_phase(),
            "visual_risk_percent": self._visual_risk_percent(),
            "active_apples": len(self._apples),
            "reset_apple_count": self.reset_apple_count,
            "pending_apples": len(self._pending_apples),
            "gift_queue": len(self._gift_queue),
            "total_ticks": self.total_ticks,
            "completed_cycles": self.completed_cycles,
            "apples_eaten": self.apples_eaten,
            "growth_apples_eaten": self.growth_apples_eaten,
            "gifts_accepted": self.gifts_accepted,
            "duplicate_gifts": self.duplicate_gifts,
            "collisions": self.collisions,
            "ambient_apples_spawned": self.ambient_apples_spawned,
        }

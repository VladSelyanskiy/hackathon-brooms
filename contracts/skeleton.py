"""Скелет стыковки. Проверяет контракты, а не воображаемую реализацию.

Запуск из корня репозитория:
    python3 -B -m contracts.skeleton

Что здесь есть: заглушки всех четырёх зон и проверка, что вызовы стыкуются.
Чего здесь НЕТ: настоящих правил, ИИ, сети, отрисовки. Заглушки намеренно
глупые — если проверка проходит только с ними, это ничего не доказывает
про реальную игру. См. раздел «Чего этот тест не проверяет» в конце.
"""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import replace

from contracts.contracts import (
    BoundaryResult,
    Color,
    CoreApi,
    ExpiryResult,
    GameSettings,
    GameState,
    LegalTurn,
    Player,
    Point,
    Room,
    RoomInfo,
    Score,
    Turn,
    TurnResult,
    cell_score2,
    format_cf,
)


# ─────────────────────────── ANDREY: ядро (заглушка) ────────────────────────

class CoreStub:
    """Заглушка. Заменяется настоящим core от Andrey."""

    def validate_boundary(self, board, territories, candidate):
        if len(candidate) < 3:
            return BoundaryResult(ok=False, error="Not neighbors")
        return BoundaryResult(ok=True, color="B", captured_indices0=())

    def new_game(self, size, first, gems, now_ms, turn_limit_ms):
        board = tuple(tuple(None for _ in range(size + 1)) for _ in range(size + 1))
        deadline = now_ms + turn_limit_ms if turn_limit_ms else None
        return GameState(
            size=size, board=board, territories=(), turn=first, turn_number=1,
            extra_turn=False, gems=gems, score2=Score(), result=None,
            end_offer=None, turn_limit_ms=turn_limit_ms, deadline_ms=deadline,
            revision=0,
        )

    def apply_turn(self, state, color, turn, now_ms):
        if color != state.turn:
            return TurnResult(ok=False, error="wrongTurn")
        if turn.place is None and turn.wall is None:
            return TurnResult(ok=False, error="invalidWall")
        board = [list(row) for row in state.board]
        if turn.place is not None:
            if board[turn.place.y][turn.place.x] is not None:
                return TurnResult(ok=False, error="occupied")
            board[turn.place.y][turn.place.x] = color
        nxt = "R" if color == "B" else "B"
        deadline = now_ms + state.turn_limit_ms if state.turn_limit_ms else None
        return TurnResult(ok=True, state=replace(
            state, board=tuple(tuple(r) for r in board), turn=nxt,
            turn_number=state.turn_number + 1, deadline_ms=deadline,
            revision=state.revision + 1,
        ))

    def find_legal_turn(self, state, color):
        for y, row in enumerate(state.board):
            for x, c in enumerate(row):
                if c is None:
                    return LegalTurn(kind="found", turn=Turn(place=Point(x, y)))
        return LegalTurn(kind="none")

    def expire_turn(self, state, now_ms):
        if state.deadline_ms is None or now_ms < state.deadline_ms:
            return ExpiryResult(state=state, expired=False)
        nxt = "R" if state.turn == "B" else "B"
        deadline = now_ms + state.turn_limit_ms if state.turn_limit_ms else None
        return ExpiryResult(expired=True, state=replace(
            state, turn=nxt, turn_number=state.turn_number + 1,
            deadline_ms=deadline, revision=state.revision + 1,
        ))


# ───────────────────────────── VLAD: ИИ (заглушка) ──────────────────────────

class AiApi:
    def choose_turn(self, state: GameState, color: Color, level: str, budget_ms: int = 1000) -> Turn:
        """Выбрать ход за color.

        Реализация для скелета:
        - всегда возвращает легальный ход (резерв: первый свободный узел)
        - учитывает level: easy / medium / hard
        - не хранит глобального состояния и выполняется быстро
        """

        empties: list[Point] = []
        for y, row in enumerate(state.board):
            for x, cell in enumerate(row):
                if cell is None:
                    empties.append(Point(x, y))

        if not empties:
            raise RuntimeError("нет ходов — сервис не должен был вызывать ИИ")

        fallback = empties[0]

        # Мягко ограничиваем количество проверяемых кандидатов, чтобы учитывать budget_ms.
        probe_limit = max(8, min(len(empties), budget_ms // 2 if budget_ms > 0 else 8))
        candidates = empties[:probe_limit]

        # Детерминированный random без глобального состояния.
        seed = (state.revision << 7) ^ (state.turn_number << 3) ^ (1 if color == "B" else 2)
        rng = random.Random(seed)

        if level == "easy":
            return Turn(place=rng.choice(candidates))

        if level == "medium":
            adjacent = [p for p in candidates if self._adjacent_own_count(state, p, color) > 0]
            if adjacent:
                return Turn(place=rng.choice(adjacent))
            return Turn(place=fallback)

        # hard (и неизвестный уровень):
        # 1) максимизируем число соседей своего цвета (8 направлений)
        # 2) при равенстве предпочитаем более центральную точку
        width = len(state.board[0])
        height = len(state.board)
        cx = (width - 1) / 2.0
        cy = (height - 1) / 2.0

        best_points: list[Point] = []
        best_key: tuple[int, float] | None = None

        for p in candidates:
            own_n = self._adjacent_own_count(state, p, color)
            center_dist2 = (p.x - cx) * (p.x - cx) + (p.y - cy) * (p.y - cy)
            key = (own_n, -center_dist2)
            if best_key is None or key > best_key:
                best_key = key
                best_points = [p]
            elif key == best_key:
                best_points.append(p)

        return Turn(place=rng.choice(best_points) if best_points else fallback)

    def _adjacent_own_count(self, state: GameState, point: Point, color: Color) -> int:
        """Сколько соседних узлов (8 направлений) занято своим цветом."""
        h = len(state.board)
        w = len(state.board[0])
        count = 0
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                nx, ny = point.x + dx, point.y + dy
                if 0 <= nx < w and 0 <= ny < h and state.board[ny][nx] == color:
                    count += 1
        return count


# ───────────────────────── ARSENIY: сервис (упрощённый) ─────────────────────

class ServiceStub:
    def __init__(self, core: CoreApi, ai):
        self.core = core
        self.ai = ai
        self.rooms: dict[str, Room] = {}
        self.counter = 0

    def _new_room(self, mode, settings, host, guest, ai_levels) -> Room:
        self.counter += 1
        rid = f"room{self.counter}"
        rng = random.Random(self.counter)
        cells = [(x, y) for y in range(settings.size) for x in range(settings.size)]
        gems = frozenset(Point(x, y) for x, y in rng.sample(cells, settings.gems_count))
        first = settings.first or random.choice(["B", "R"])
        state = self.core.new_game(settings.size, first, gems,
                                   int(time.time() * 1000), settings.turn_limit_ms)
        colors = {"B": host, "R": guest} if first == "B" else {"B": guest, "R": host}
        room = Room(id=rid, mode=mode, host=host, guest=guest, settings=settings,
                    gems=gems, state=state, colors=colors, ai_levels=ai_levels)
        self.rooms[rid] = room
        return room

    async def start_local(self, first_p, second_p, settings):
        return self._new_room("local", settings, first_p, second_p,
                              {"B": None, "R": None})

    async def create_room(self, host, settings):
        self.counter += 1
        rid = f"room{self.counter}"
        room = Room(id=rid, mode="network", host=host, guest=None, settings=settings,
                    gems=frozenset(), state=None, colors={}, ai_levels={})
        self.rooms[rid] = room
        return room

    async def join_room(self, room_id, guest):
        room = self.rooms.get(room_id)
        if room is None or room.guest is not None:
            return None
        del self.rooms[room_id]
        return self._new_room("network", room.settings, room.host, guest,
                              {"B": None, "R": None})

    async def start_vs_ai(self, human, human_color, level, settings):
        ai_color = "R" if human_color == "B" else "B"
        ai_levels = {human_color: None, ai_color: level}
        # Первым ходит человек, если не задано иное
        settings = replace(settings, first=settings.first or human_color)
        room = self._new_room("vs_ai", settings, human, None, ai_levels)
        # За сторону ИИ конкретного игрока нет — colors[ai_color] = None.
        # Человека НЕ затираем.
        colors = dict(room.colors)
        colors[human_color] = human
        colors[ai_color] = None
        room = replace(room, colors=colors)
        self.rooms[room.id] = room
        return room

    async def start_demo(self, black_level, red_level, settings):
        bot = Player(id="bot" * 21 + "b", name="Computer")
        room = self._new_room("demo", settings, bot, bot,
                              {"B": black_level, "R": red_level})
        room = replace(room, colors={"B": None, "R": None})
        self.rooms[room.id] = room
        return room

    def list_rooms(self):
        return [RoomInfo(id=r.id, host_name=r.host.name, size=r.settings.size,
                         turn_limit_ms=r.settings.turn_limit_ms)
                for r in self.rooms.values() if r.mode == "network" and r.state is None]

    def get_room(self, room_id):
        return self.rooms.get(room_id)

    def submit_turn(self, room_id, actor_id, expected_revision, turn):
        room = self.rooms.get(room_id)
        if room is None or room.state is None:
            return TurnResult(ok=False, error="gameOver")
        color = next((c for c, p in room.colors.items() if p.id == actor_id), None)
        if color is None:
            return TurnResult(ok=False, error="wrongActor")
        if room.state.revision != expected_revision:
            return TurnResult(ok=False, error="staleRevision")
        res = self.core.apply_turn(room.state, color, turn, int(time.time() * 1000))
        if res.ok and res.state is not None:
            self.rooms[room_id] = replace(room, state=res.state)
        return res

    def expire_if_needed(self, room_id, now_ms):
        room = self.rooms.get(room_id)
        if room is None or room.state is None:
            return None
        exp = self.core.expire_turn(room.state, now_ms)
        if not exp.expired:
            return None
        self.rooms[room_id] = replace(room, state=exp.state)
        return exp.state

    def offer_end(self, room_id, actor_id, expected_revision):
        room = self.rooms.get(room_id)
        if room is None or room.state is None:
            return TurnResult(ok=False, error="gameOver")
        color = next((c for c, p in room.colors.items() if p.id == actor_id), None)
        if color is None:
            return TurnResult(ok=False, error="wrongActor")
        if room.state.revision != expected_revision:
            return TurnResult(ok=False, error="staleRevision")
        if room.state.end_offer is not None:
            return TurnResult(ok=False, error="pendingOffer")
        state = replace(room.state, end_offer=color, revision=room.state.revision + 1)
        self.rooms[room_id] = replace(room, state=state)
        return TurnResult(ok=True, state=state)

    def answer_end(self, room_id, actor_id, expected_revision, accept):
        room = self.rooms.get(room_id)
        if room is None or room.state is None:
            return TurnResult(ok=False, error="gameOver")
        color = next((c for c, p in room.colors.items() if p.id == actor_id), None)
        if color is None:
            return TurnResult(ok=False, error="wrongActor")
        if room.state.revision != expected_revision:
            return TurnResult(ok=False, error="staleRevision")
        if room.state.end_offer is None or room.state.end_offer == color:
            return TurnResult(ok=False, error="invalidOffer")
        state = replace(room.state, end_offer=None, revision=room.state.revision + 1)
        self.rooms[room_id] = replace(room, state=state)
        return TurnResult(ok=True, state=state)

    async def set_ai_level(self, room_id, color, level):
        room = self.rooms.get(room_id)
        if room:
            levels = dict(room.ai_levels)
            levels[color] = level
            self.rooms[room_id] = replace(room, ai_levels=levels)

    def play_ai_turn(self, room_id, color):
        room = self.rooms.get(room_id)
        if room is None or room.state is None:
            return TurnResult(ok=False, error="gameOver")
        if room.ai_levels.get(color) is None:
            return TurnResult(ok=False, error="wrongTurn")
        turn = self.ai.choose_turn(room.state, color, room.ai_levels[color])
        # ИИ ходит от имени цвета, а не игрока: actor_id не нужен
        res = self.core.apply_turn(room.state, color, turn, int(time.time() * 1000))
        if res.ok and res.state is not None:
            self.rooms[room_id] = replace(room, state=res.state)
        return res

    def history(self): return []
    def ranking(self): return []
    def replay(self, game_id): return []


# ─────────────────────────────── ПРОВЕРКА ───────────────────────────────────

def main() -> int:
    core, ai = CoreStub(), AiApi()
    service = ServiceStub(core, ai)
    failures: list[str] = []

    def check(name: str, cond: bool) -> None:
        print(("  PASS  " if cond else "  FAIL  ") + name)
        if not cond:
            failures.append(name)

    host = Player(id="a" * 64, name="Arseniy")
    guest = Player(id="b" * 64, name="Grisha")

    print("1. Часть 2: локальная игра стартует сразу, в лобби не попадает")
    local = asyncio.run(service.start_local(host, guest, GameSettings(size=10, gems_count=3)))
    check("партия начата", local.state is not None)
    check("режим local", local.mode == "local")
    check("кладов ровно 3", len(local.gems) == 3)
    check("клады внутри поля", all(0 <= g.x < 10 and 0 <= g.y < 10 for g in local.gems))
    check("не в сетевом лобби", all(r.id != local.id for r in service.list_rooms()))

    print("2. Часть 3: сетевая комната ждёт второго, потом стартует")
    room = asyncio.run(service.create_room(host, GameSettings(size=10)))
    check("state=None до подключения", room.state is None)
    check("видна в лобби", len(service.list_rooms()) == 1)
    joined = asyncio.run(service.join_room(room.id, guest))
    check("второй подключился", joined is not None and joined.state is not None)
    check("ушла из лобби", len(service.list_rooms()) == 0)
    check("оба цвета заняты", set(joined.colors) == {"B", "R"})
    check("третий не влезет",
          asyncio.run(service.join_room(room.id, Player("c" * 64, "Third"))) is None)

    print("3. Ход: actor_id из сессии, revision проверяется")
    st = joined.state
    actor_id = joined.colors[st.turn].id
    res = service.submit_turn(joined.id, actor_id, st.revision, Turn(place=Point(3, 4)))
    check("ход принят", res.ok)
    check("точка в board[y][x]", res.state.board[4][3] == st.turn)
    check("очередь передана", res.state.turn != st.turn)

    print("4. Защита от подделки и устаревшего снимка")
    res = service.submit_turn(joined.id, "z" * 64, 1, Turn(place=Point(5, 5)))
    check("чужой actor_id -> wrongActor", not res.ok and res.error == "wrongActor")
    res = service.submit_turn(joined.id, actor_id, 0, Turn(place=Point(5, 5)))
    check("старый revision -> staleRevision",
          not res.ok and res.error == "staleRevision")

    print("5. Часть 4: против компьютера, уровень меняется на ходу")
    vs_ai = asyncio.run(service.start_vs_ai(host, "B", "hard", GameSettings(size=8)))
    check("ИИ за красных", vs_ai.ai_levels["R"] == "hard")
    check("человек за чёрных", vs_ai.ai_levels["B"] is None)
    check("первым ходит человек", vs_ai.state.turn == "B")
    res = service.play_ai_turn(vs_ai.id, "B")
    check("за человека ИИ не играет", not res.ok and res.error == "wrongTurn")
    # Человек сходил, теперь очередь ИИ
    human_res = service.submit_turn(
        vs_ai.id, host.id, vs_ai.state.revision, Turn(place=Point(0, 0)))
    check("человек сходил", human_res.ok)
    check("очередь у ИИ", human_res.state.turn == "R")
    res = service.play_ai_turn(vs_ai.id, "R")
    check("ИИ сходил", res.ok)
    asyncio.run(service.set_ai_level(vs_ai.id, "R", "easy"))
    check("уровень переключён", service.get_room(vs_ai.id).ai_levels["R"] == "easy")

    print("6. Часть 5.6: демо, разные стратегии за цвета")
    demo = asyncio.run(service.start_demo("easy", "hard", GameSettings(size=6)))
    check("B=easy, R=hard", demo.ai_levels == {"B": "easy", "R": "hard"})
    check("обе стороны под ИИ", all(v is not None for v in demo.ai_levels.values()))
    res = service.play_ai_turn(demo.id, demo.state.turn)
    check("демо сходило", res.ok)

    print("7. Часть 5.1: таймер хранит длительность в состоянии")
    timed = asyncio.run(service.start_local(host, guest, GameSettings(size=6, turn_limit_ms=500)))
    check("turn_limit_ms в состоянии", timed.state.turn_limit_ms == 500)
    check("deadline выставлен", timed.state.deadline_ms is not None)
    exp = core.expire_turn(timed.state, timed.state.deadline_ms + 1)
    check("истечение обнаружено", exp.expired)
    check("ход передан", exp.state.turn != timed.state.turn)
    check("новый дедлайн назначен", exp.state.deadline_ms is not None)
    exp2 = core.expire_turn(timed.state, timed.state.deadline_ms - 1)
    check("до дедлайна не истекает", not exp2.expired)

    print("8. Часть 5.2: стоимость клетки, клад не умножается на 5")
    check("обычная половина = 1", cell_score2(False, 1) == 1)
    check("обычная целиком = 2", cell_score2(False, 2) == 2)
    check("половина клада = 4", cell_score2(True, 1) == 4)
    check("клад целиком = 10", cell_score2(True, 2) == 10)
    check("не покрыта = 0", cell_score2(True, 0) == 0)

    print("9. Часть 1: format_cf — единственное место с +1")
    check("OK + [0,2] -> 'OK\\n1 3\\n'",
          format_cf(BoundaryResult(ok=True, color="R", captured_indices0=(0, 2)))
          == "OK\n1 3\n")
    check("OK + [] -> 'OK\\n\\n'",
          format_cf(BoundaryResult(ok=True, color="R")) == "OK\n\n")
    check("ошибка одной строкой",
          format_cf(BoundaryResult(ok=False, error="Inside")) == "Inside\n")

    print("10. Досрочное завершение: отвечает только соперник")
    # Перечитываем комнату: после ходов в тестах 3-4 снимок устарел
    fresh = service.get_room(joined.id)
    st = fresh.state
    res = service.offer_end(joined.id, fresh.colors[st.turn].id, st.revision)
    check("предложение принято", res.ok)
    res2 = service.offer_end(joined.id, fresh.colors[st.turn].id, res.state.revision)
    check("второе предложение -> pendingOffer",
          not res2.ok and res2.error == "pendingOffer")
    res3 = service.answer_end(joined.id, fresh.colors[st.turn].id,
                              res.state.revision, True)
    check("автор не может ответить себе -> invalidOffer",
          not res3.ok and res3.error == "invalidOffer")

    print()
    if failures:
        print(f"ПРОВАЛЕНО: {len(failures)}")
        for f in failures:
            print("  -", f)
        return 1
    print("ВЫЗОВЫ СТЫКУЮТСЯ (на заглушках — см. предупреждение ниже)")
    print()
    print("Чего этот тест НЕ проверяет:")
    print("  - настоящие правила: захват, поглощение, перекраску, площадь")
    print("  - что find_legal_turn не врёт на полном поле 20x20")
    print("  - что ИИ возвращает легальный ход")
    print("  - две реальные вкладки браузера и гонку между ними")
    print("  - что NiceGUI монтируется в FastAPI (проверяется запуском)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

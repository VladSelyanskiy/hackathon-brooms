"""GameService: комнаты, ходы, режимы, таймеры.

Один экземпляр на процесс. Внутри — словарь комнат и блокировка на комнату.
Все методы соответствуют GameService из contracts/contracts.py.

Главные инварианты:
  - state меняется только через core.apply_turn / core.expire_turn
  - revision растёт ровно на 1 за принятую команду
  - ошибки не бросают исключений, а возвращают TurnResult(ok=False, error=...)
  - любая операция над комнатой берёт её блокировку
"""

from __future__ import annotations

import asyncio
import random
import secrets
import time
from dataclasses import replace
from typing import Callable

from contracts.contracts import (
    GAME_MIN_SIZE,
    MAX_SIZE,
    Color,
    CoreApi,
    GameMode,
    GameSettings,
    GameState,
    Level,
    Player,
    Point,
    Room,
    RoomInfo,
    Turn,
    TurnResult,
)

from app.stubs import AiStub, CoreStub


class Service:
    """Реализация GameService.

    core и ai передаются снаружи: это позволяет работать на заглушках,
    пока Андрей и Влад не отдали код, и переключиться одной строкой.
    """

    def __init__(
        self,
        core: CoreApi | None = None,
        ai: object | None = None,
        now: Callable[[], int] | None = None,
        random_source: Callable[[], float] | None = None,
        store: object | None = None,
    ) -> None:
        self.core: CoreApi = core or CoreStub()
        self.ai = ai or AiStub()
        self.now = now or (lambda: int(time.time() * 1000))
        self.random = random_source or random.random
        self.store = store
        self.rooms: dict[str, Room] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._counter = 0
        # Кадры партии для повтора (часть 5.5). Ключ — id комнаты.
        # Хранятся в памяти и пишутся на диск вместе с финалом.
        self._frames: dict[str, list[GameState]] = {}
        # Время старта партии (часть 5.3: «когда играли»)
        self._started_at: dict[str, int] = {}
        # Очередь сохранений: пишем на диск вне блокировки комнаты
        self._pending_saves: list[tuple[Room, list[GameState], int, int]] = []
        # Когда партия завершилась — для cleanup_finished
        self._finished_at: dict[str, int] = {}

    # ─────────────────────────── служебное ────────────────────────────

    def _lock(self, room_id: str) -> asyncio.Lock:
        lock = self._locks.get(room_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[room_id] = lock
        return lock

    @staticmethod
    def _validate_settings(settings: GameSettings) -> None:
        """Проверить настройки до старта партии.

        Часть 2 требует размер поля от 4 до 20. Без этой проверки
        GameSettings(size=3) молча уходил в core.
        """
        if not GAME_MIN_SIZE <= settings.size <= MAX_SIZE:
            raise ValueError(
                f"размер поля должен быть от {GAME_MIN_SIZE} до {MAX_SIZE}, "
                f"получено {settings.size}"
            )
        if settings.turn_limit_ms is not None and settings.turn_limit_ms <= 0:
            raise ValueError(
                f"время на ход должно быть положительным, получено {settings.turn_limit_ms}"
            )
        if settings.gems_count < 0:
            raise ValueError(f"кладов не может быть отрицательно: {settings.gems_count}")
        max_gems = settings.size * settings.size
        if settings.gems_count > max_gems:
            raise ValueError(
                f"кладов {settings.gems_count} больше, чем клеток {max_gems}"
            )

    def _next_id(self) -> str:
        self._counter += 1
        return f"g{self._counter}-{secrets.token_hex(3)}"

    def _pick_first(self, settings: GameSettings) -> Color:
        if settings.first is not None:
            return settings.first
        return "B" if self.random() < 0.5 else "R"

    def _sample_gems(self, settings: GameSettings, rng: random.Random) -> frozenset[Point]:
        if settings.gems_count <= 0:
            return frozenset()
        cells = [
            (x, y) for y in range(settings.size) for x in range(settings.size)
        ]
        count = min(settings.gems_count, len(cells))
        return frozenset(Point(x, y) for x, y in rng.sample(cells, count))

    def _start(
        self,
        mode: GameMode,
        settings: GameSettings,
        host: Player,
        guest: Player | None,
        colors: dict[Color, Player | None],
        ai_levels: dict[Color, Level | None],
    ) -> Room:
        """Создать комнату с уже начатой партией."""
        self._validate_settings(settings)
        room_id = self._next_id()
        rng = random.Random(room_id)
        gems = self._sample_gems(settings, rng)
        first = self._pick_first(settings)
        state = self.core.new_game(
            settings.size, first, gems, self.now(), settings.turn_limit_ms
        )
        room = Room(
            id=room_id, mode=mode, host=host, guest=guest, settings=settings,
            gems=gems, state=state, colors=colors, ai_levels=ai_levels,
        )
        self.rooms[room_id] = room
        self._locks[room_id] = asyncio.Lock()
        self._started_at[room_id] = self.now()
        self._frames[room_id] = [state]
        return room

    @staticmethod
    def _guard(fn, *args, **kwargs) -> TurnResult:
        """Вызвать core/ai, превратив исключение в TurnResult.

        Контракт обещает, что ошибки возвращаются через TurnResult, а не
        бросаются. Но core и ai пишут другие люди: баг в них не должен
        показывать игроку трейсбек и ронять страницу.
        """
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 — граница доверия
            print(f"[app] исключение в правилах/ИИ: {type(exc).__name__}: {exc}")
            return TurnResult(ok=False, error="internalError")

    def _color_of(self, room: Room, actor_id: str) -> Color | None:
        """Какой цвет у этого участника. None — не участник."""
        for color, player in room.colors.items():
            if player is not None and player.id == actor_id:
                return color
        return None

    # ──────────────────── старт четырёх режимов ───────────────────────

    async def start_local(
        self, first: Player, second: Player, settings: GameSettings
    ) -> Room:
        """Часть 2. Два человека за одним компьютером.

        Если оба игрока пришли из одной браузерной сессии (одинаковый id),
        цвета станут неразличимы: _color_of вернёт первый подходящий.
        Поэтому в локальном режиме id разводятся суффиксом цвета.
        """
        first_id = first.id if first.id != second.id else f"local:{first.id}:B"
        second_id = second.id if first.id != second.id else f"local:{second.id}:R"
        first_p = replace(first, id=first_id)
        second_p = replace(second, id=second_id)
        return self._start(
            "local", settings, first_p, second_p,
            {"B": first_p, "R": second_p}, {"B": None, "R": None},
        )

    async def create_room(self, host: Player, settings: GameSettings) -> Room:
        """Часть 3.1. Сетевая игра, ждём второго. Партия ещё не начата."""
        self._validate_settings(settings)
        room_id = self._next_id()
        room = Room(
            id=room_id, mode="network", host=host, guest=None, settings=settings,
            gems=frozenset(), state=None, colors={}, ai_levels={},
        )
        self.rooms[room_id] = room
        self._locks[room_id] = asyncio.Lock()
        return room

    async def join_room(self, room_id: str, guest: Player) -> Room | None:
        """Часть 3.1. Занять второе место. None — места нет или комнаты нет."""
        room = self.rooms.get(room_id)
        if room is None or room.mode != "network" or room.state is not None:
            return None
        if room.guest is not None:
            return None
        if room.host.id == guest.id:
            # Один и тот же человек не может играть сам с собой по сети
            return None

        first = self._pick_first(room.settings)
        # Цвета фиксированы (host — чёрные), а first — случайно выбранный ЦВЕТ
        # первого хода. Раньше цвета назначались по first, поэтому host всегда
        # получал цвет первого хода и всегда ходил первым: часть 3.2 требует
        # случайного выбора игрока, а не цвета.
        colors: dict[Color, Player | None] = {"B": room.host, "R": guest}
        rng = random.Random(room_id)
        gems = self._sample_gems(room.settings, rng)
        state = self.core.new_game(
            room.settings.size, first, gems, self.now(),
            room.settings.turn_limit_ms,
        )
        started = replace(
            room, guest=guest, gems=gems, state=state, colors=colors,
            ai_levels={"B": None, "R": None},
        )
        self.rooms[room_id] = started
        self._started_at[room_id] = self.now()
        self._frames[room_id] = [state]
        return started

    async def start_vs_ai(
        self, human: Player, human_color: Color, level: Level, settings: GameSettings
    ) -> Room:
        """Часть 4. Человек против компьютера."""
        ai_color: Color = "R" if human_color == "B" else "B"
        settings = replace(settings, first=settings.first or human_color)
        colors: dict[Color, Player | None] = {human_color: human, ai_color: None}
        ai_levels: dict[Color, Level | None] = {human_color: None, ai_color: level}
        return self._start("vs_ai", settings, human, None, colors, ai_levels)

    async def start_demo(
        self, black_level: Level, red_level: Level, settings: GameSettings
    ) -> Room:
        """Часть 5.6. Компьютер сам с собой."""
        bot = Player(id="demo", name="Компьютер")
        return self._start(
            "demo", settings, bot, None,
            {"B": None, "R": None},
            {"B": black_level, "R": red_level},
        )

    # ─────────────────────────── лобби ────────────────────────────────

    def list_rooms(self) -> list[RoomInfo]:
        """Ожидающие второго игрока. Только сетевые и только не начатые."""
        return [
            RoomInfo(
                id=r.id, host_name=r.host.name, size=r.settings.size,
                turn_limit_ms=r.settings.turn_limit_ms,
            )
            for r in self.rooms.values()
            if r.mode == "network" and r.state is None and r.guest is None
        ]

    def get_room(self, room_id: str) -> Room | None:
        return self.rooms.get(room_id)

    def resume(self, room_id: str, actor_id: str) -> Room | None:
        """Вернуть комнату, если этот игрок в ней участвует.

        Нужно после обновления страницы: комната живёт в памяти сервера,
        но UI после F5 открывает лобби и теряет её. С room_id и actor_id
        (оба лежат в browser storage) игрок возвращается в свою партию.

        None — комнаты нет, партия удалена или actor_id не участник.
        Проверка участника обязательна: иначе зная room_id можно
        подсмотреть чужую партию.
        """
        room = self.rooms.get(room_id)
        if room is None:
            return None
        if self._color_of(room, actor_id) is None:
            return None
        return room

    def my_rooms(self, actor_id: str) -> list[Room]:
        """Незавершённые партии этого игрока, новые первыми.

        UI показывает их как «вернуться в партию» после перезагрузки.
        Завершённые не отдаём: они уже в истории.
        """
        found = [
            room
            for room in self.rooms.values()
            if room.state is not None
            and room.state.result is None
            and self._color_of(room, actor_id) is not None
        ]
        found.sort(key=lambda r: r.state.revision if r.state else 0, reverse=True)
        return found

    def cleanup_finished(self, keep_ms: int = 600_000) -> int:
        """Удалить давно завершённые комнаты из памяти.

        Без этого rooms, _locks и _started_at растут на каждой партии:
        за день демонстрации наберутся сотни. История уже на диске,
        повтор доступен через store.replay.

        keep_ms — сколько держать после финала (по умолчанию 10 минут):
        чтобы игрок успел посмотреть результат и открыть повтор.
        """
        now = self.now()
        removed = 0
        for room_id, room in list(self.rooms.items()):
            if room.state is None or room.state.result is None:
                continue
            finished_at = self._finished_at.get(room_id)
            if finished_at is None:
                self._finished_at[room_id] = now
                continue
            if now - finished_at < keep_ms:
                continue
            self.rooms.pop(room_id, None)
            self._locks.pop(room_id, None)
            self._started_at.pop(room_id, None)
            self._frames.pop(room_id, None)
            self._finished_at.pop(room_id, None)
            removed += 1
        return removed

    # ──────────────────────────── ходы ────────────────────────────────

    async def submit_turn(
        self,
        room_id: str,
        actor_id: str,
        expected_revision: int,
        turn: Turn,
    ) -> TurnResult:
        """Применить ход.

        Порядок проверок строго по контракту:
          1. комната существует, партия идёт
          2. истёк ли дедлайн -> expire ДО проверки хода
          3. actor_id — участник, его цвет == state.turn
          4. expected_revision == state.revision
          5. core.apply_turn
        """
        async with self._lock(room_id):
            room = self.rooms.get(room_id)
            if room is None or room.state is None:
                return TurnResult(ok=False, error="gameOver")

            # 2. Сначала разбираемся с истёкшим временем
            room = self._expire_locked(room)

            if room.state.result is not None:
                return TurnResult(ok=False, error="gameOver")

            # 3. Участник ли это комнаты
            color = self._color_of(room, actor_id)
            if color is None:
                return TurnResult(ok=False, error="wrongActor")

            # 4. Не играет ли клиент по устаревшему снимку.
            #    Проверяем ДО очереди: если снимок устарел, то и turn мог
            #    смениться, и wrongTurn вводил бы в заблуждение —
            #    игрок думал бы, что ходит не он, хотя просто экран старый.
            if expected_revision != room.state.revision:
                return TurnResult(ok=False, error="staleRevision")

            # 5. Чей сейчас ход
            if color != room.state.turn:
                return TurnResult(ok=False, error="wrongTurn")

            # Висящее предложение завершения блокирует ходы: иначе партия
            # продолжается, а флаг end_offer остаётся висеть.
            if room.state.end_offer is not None:
                return TurnResult(ok=False, error="pendingOffer")

            # 5. Правила
            result = self._guard(
                self.core.apply_turn, room.state, color, turn, self.now()
            )
            if not result.ok or result.state is None:
                return result

            self._commit(room, result.state)
            return result

    async def _finish_no_moves(
        self, room_id: str, expected_revision: int | None = None
    ) -> TurnResult:
        """Завершить партию по отсутствию ходов. Вызывать под блокировкой.

        expected_revision — снимок, по которому решалось «ходов нет». Пока
        ИИ думал, состояние могло уехать: таймер передал ход, соперник
        сходил. Без сверки старый результат «none» закрывал НОВОЕ состояние,
        в котором ход есть. Это БАГ 5 из HANDOFF.
        """
        room = self.rooms.get(room_id)
        if room is None or room.state is None:
            return TurnResult(ok=False, error="gameOver")
        if room.state.result is not None:
            return TurnResult(ok=True, state=room.state)
        if expected_revision is not None and room.state.revision != expected_revision:
            # состояние изменилось — решение о конце больше не действительно
            return TurnResult(ok=False, error="staleRevision")

        from contracts.contracts import GameResult

        score = room.state.score2
        if score.B > score.R:
            winner: Color | str = "B"
        elif score.R > score.B:
            winner = "R"
        else:
            winner = "draw"
        state = replace(
            room.state,
            result=GameResult(reason="noMoves", winner=winner, score2=score),
            deadline_ms=None,
            revision=room.state.revision + 1,
        )
        self._commit(room, state)
        return TurnResult(ok=True, state=state)

    async def expire_if_needed(self, room_id: str, now_ms: int) -> GameState | None:
        """Передать ход, если время вышло. None — ничего не изменилось."""
        async with self._lock(room_id):
            room = self.rooms.get(room_id)
            if room is None or room.state is None:
                return None
            before = room.state.revision
            room = self._expire_locked(room, now_ms)
            return room.state if room.state.revision != before else None

    def _expire_locked(self, room: Room, now_ms: int | None = None) -> Room:
        """Применить истечение дедлайна. Вызывать только под блокировкой.

        Идёт через _commit, а не напрямую: пропуск по времени — такое же
        событие партии, он должен попасть в кадры повтора.
        """
        assert room.state is not None
        try:
            expiry = self.core.expire_turn(
                room.state, now_ms if now_ms is not None else self.now()
            )
        except Exception as exc:  # noqa: BLE001 — баг в core не должен ронять ход
            print(f"[app] исключение в expire_turn: {type(exc).__name__}: {exc}")
            return room
        if not expiry.expired:
            return room
        self._commit(room, expiry.state)
        return self.rooms[room.id]

    def _commit(self, room: Room, state: GameState) -> None:
        """Записать новое состояние и, если партия кончилась, поставить
        сохранение в очередь.

        На диск НЕ пишем здесь: Store._flush делает fsync и os.replace,
        а мы внутри блокировки комнаты в единственном event loop. Запись
        на 200 мс остановила бы все комнаты и таймер.

        Вместо этого кладём задачу в очередь, её разбирает _writer_loop
        вне блокировки. Ошибка записи не теряет партию: она остаётся
        в очереди и повторяется на следующем тике.
        """
        updated = replace(room, state=state)
        self.rooms[room.id] = updated

        frames = self._frames.get(room.id)
        if frames is not None:
            frames.append(state)

        if state.result is not None and self.store is not None:
            started = self._started_at.get(room.id, self.now())
            self._pending_saves.append((
                updated,
                list(frames) if frames is not None else [state],
                started,
                self.now(),
            ))
            # Комната завершена — кадры больше не нужны в памяти
            self._frames.pop(room.id, None)

    async def flush_pending_saves(self) -> int:
        """Записать накопленные сохранения. Возвращает число успешных.

        Вызывать из серверного таймера. Запись идёт в потоке, поэтому
        fsync не блокирует event loop.
        """
        if self.store is None or not self._pending_saves:
            return 0

        batch = self._pending_saves[:]
        written = 0
        for room, frames, started, ended in batch:
            try:
                await asyncio.to_thread(
                    self.store.add_replay, room, frames,
                    started_at_ms=started, ended_at_ms=ended,
                )
            except Exception as exc:  # noqa: BLE001 — не теряем партию
                print(f"[app] не удалось сохранить партию {room.id}: {exc}")
                continue
            self._pending_saves.remove((room, frames, started, ended))
            written += 1
        return written

    # ──────────────── досрочное завершение (часть 3.3) ────────────────

    async def offer_end(
        self, room_id: str, actor_id: str, expected_revision: int
    ) -> TurnResult:
        async with self._lock(room_id):
            room = self.rooms.get(room_id)
            if room is None or room.state is None:
                return TurnResult(ok=False, error="gameOver")
            room = self._expire_locked(room)
            if room.state.result is not None:
                return TurnResult(ok=False, error="gameOver")
            color = self._color_of(room, actor_id)
            if color is None:
                return TurnResult(ok=False, error="wrongActor")
            if expected_revision != room.state.revision:
                return TurnResult(ok=False, error="staleRevision")
            if room.state.end_offer is not None:
                return TurnResult(ok=False, error="pendingOffer")
            state = replace(
                room.state, end_offer=color, revision=room.state.revision + 1
            )
            self._commit(room, state)
            return TurnResult(ok=True, state=state)

    async def answer_end(
        self, room_id: str, actor_id: str, expected_revision: int, accept: bool
    ) -> TurnResult:
        async with self._lock(room_id):
            room = self.rooms.get(room_id)
            if room is None or room.state is None:
                return TurnResult(ok=False, error="gameOver")
            room = self._expire_locked(room)
            if room.state.result is not None:
                return TurnResult(ok=False, error="gameOver")
            color = self._color_of(room, actor_id)
            if color is None:
                return TurnResult(ok=False, error="wrongActor")
            if expected_revision != room.state.revision:
                return TurnResult(ok=False, error="staleRevision")
            offer = room.state.end_offer
            if offer is None or offer == color:
                # Отвечать может только соперник автора предложения
                return TurnResult(ok=False, error="invalidOffer")

            if not accept:
                state = replace(
                    room.state, end_offer=None, revision=room.state.revision + 1
                )
                self._commit(room, state)
                return TurnResult(ok=True, state=state)

            from contracts.contracts import GameResult

            score = room.state.score2
            if score.B > score.R:
                winner: Color | str = "B"
            elif score.R > score.B:
                winner = "R"
            else:
                winner = "draw"
            state = replace(
                room.state,
                end_offer=None,
                result=GameResult(reason="agreement", winner=winner, score2=score),
                deadline_ms=None,
                revision=room.state.revision + 1,
            )
            self._commit(room, state)
            return TurnResult(ok=True, state=state)

    async def resign(self, room_id: str, actor_id: str, expected_revision: int) -> TurnResult:
        """Сдаться. Завершает партию сразу, без подтверждения соперника.

        Нужно для партии против компьютера: подтвердить согласие там некому,
        а часть 2.6 требует возможность закончить досрочно в любом режиме.
        В сетевой игре с человеком используется offer_end/answer_end.
        """
        async with self._lock(room_id):
            room = self.rooms.get(room_id)
            if room is None or room.state is None:
                return TurnResult(ok=False, error="gameOver")
            room = self._expire_locked(room)
            if room.state.result is not None:
                return TurnResult(ok=False, error="gameOver")
            color = self._color_of(room, actor_id)
            if color is None:
                return TurnResult(ok=False, error="wrongActor")
            if expected_revision != room.state.revision:
                return TurnResult(ok=False, error="staleRevision")

            from contracts.contracts import GameResult

            score = room.state.score2
            if score.B > score.R:
                winner: Color | str = "B"
            elif score.R > score.B:
                winner = "R"
            else:
                winner = "draw"
            state = replace(
                room.state,
                end_offer=None,
                result=GameResult(reason="agreement", winner=winner, score2=score),
                deadline_ms=None,
                revision=room.state.revision + 1,
            )
            self._commit(room, state)
            return TurnResult(ok=True, state=state)

    # ──────────────── игра против компьютера (часть 4) ────────────────

    async def set_ai_level(
        self, room_id: str, color: Color, level: Level | None
    ) -> None:
        """Сменить уровень ИИ. None — за этот цвет играет человек.

        Асинхронный и под блокировкой: иначе смена уровня во время хода ИИ
        даст гонку с play_ai_turn, который читает ai_levels.
        """
        async with self._lock(room_id):
            room = self.rooms.get(room_id)
            if room is None:
                return
            levels = dict(room.ai_levels)
            levels[color] = level
            self.rooms[room_id] = replace(room, ai_levels=levels)

    async def play_ai_turn(self, room_id: str, color: Color) -> TurnResult:
        """Сходить за ИИ. Только если за этот цвет действительно играет ИИ.

        Раздумья ИИ идут ВНЕ блокировки комнаты: hard может думать секунду,
        и держать всё это время блокировку — значит заморозить второго игрока
        и все остальные комнаты (они в одном event loop).

        Поэтому: снять снимок под блокировкой, подумать без неё, затем
        применить ход под блокировкой, сверив revision. Если за время
        раздумий состояние уехало — ход отменяется, ИИ переспросят.
        """
        # 1. Снимок под блокировкой
        async with self._lock(room_id):
            room = self.rooms.get(room_id)
            if room is None or room.state is None:
                return TurnResult(ok=False, error="gameOver")
            room = self._expire_locked(room)
            if room.state.result is not None:
                return TurnResult(ok=False, error="gameOver")

            level = room.ai_levels.get(color)
            if level is None or room.state.turn != color:
                return TurnResult(ok=False, error="wrongTurn")

            snapshot = room.state

        # 2. Тяжёлый поиск и раздумья — в отдельном потоке.
        #    Синхронный вызов здесь заморозил бы весь event loop: таймер,
        #    второго игрока и все остальные комнаты.
        try:
            legal = await asyncio.to_thread(
                self.core.find_legal_turn, snapshot, color
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[app] исключение в find_legal_turn: {exc}")
            return TurnResult(ok=False, error="internalError")
        if legal.kind == "none":
            # Ходов нет — надо ЗАФИКСИРОВАТЬ конец партии, а не просто
            # вернуть ошибку. Иначе комната остаётся активной с result=None,
            # таймер продолжает тикать, и партия висит вечно.
            # revision снимка: если состояние уехало, конец не фиксируем.
            return await self._finish_no_moves(room_id, snapshot.revision)

        try:
            turn = await asyncio.to_thread(
                self.ai.choose_turn, snapshot, color, level
            )
        except Exception as exc:  # noqa: BLE001
            # ИИ может обнаружить, что ходов нет — это конец партии,
            # а не сбой. Отличаем по имени класса, чтобы не тянуть
            # зависимость app -> ai.
            if type(exc).__name__ == "NoMovesAvailable":
                return await self._finish_no_moves(room_id, snapshot.revision)
            print(f"[app] исключение в ИИ: {exc}")
            return TurnResult(ok=False, error="internalError")

        # 3. Применение под блокировкой со сверкой revision
        async with self._lock(room_id):
            room = self.rooms.get(room_id)
            if room is None or room.state is None:
                return TurnResult(ok=False, error="gameOver")
            if room.state.revision != snapshot.revision:
                return TurnResult(ok=False, error="staleRevision")
            # Одинаковая revision не значит, что дедлайн не истёк: ИИ мог
            # думать дольше лимита, а серверный тик ещё не сработал. Без этой
            # проверки бот ходил после дедлайна (БАГ 6 из HANDOFF).
            room = self._expire_locked(room)
            if room.state.revision != snapshot.revision:
                return TurnResult(ok=False, error="staleRevision")
            if room.state.result is not None:
                return TurnResult(ok=False, error="gameOver")
            result = self._guard(
                self.core.apply_turn, room.state, color, turn, self.now()
            )
            if not result.ok or result.state is None:
                return result
            self._commit(room, result.state)
            return result

    # ──────────────────── история и рейтинг (5.3–5.5) ─────────────────

    def history(self):
        return self.store.list() if self.store is not None else []

    def ranking(self):
        return self.store.ranking() if self.store is not None else []

    def replay(self, game_id: str) -> list[GameState]:
        """Кадры партии. Пустой список — игры нет или повтор не сохранён."""
        if self.store is None:
            return []
        return self.store.replay(game_id) or []
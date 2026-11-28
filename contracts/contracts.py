"""КОНТРАКТЫ. Единственный файл, который связывает четырёх человек.

НЕ МЕНЯТЬ без согласия всех четверых. Если сигнатура неудобна — скажи в чат,
а не правь молча: остальные уже пишут код против неё.

Архитектура в одном абзаце
--------------------------
Один Python-процесс. Arseniy поднимает FastAPI, Grisha монтирует в него NiceGUI
через `ui.run_with(app, mount_path="/")`. NiceGUI рендерит страницы на сервере
и общается с браузером своим WebSocket-протоколом. Значит между фронтом и бэком
НЕТ HTTP: Grisha вызывает функции Arseniy напрямую, в том же процессе.
Между бэком и ядром тоже нет сериализации: Arseniy вызывает функции Andrey.
Vlad реализует одну функцию, которую вызывает и бэк, и деморежим.

    браузер ──(NiceGUI WS)──> NiceGUI pages (Grisha)
                                    │  прямой вызов Python
                                    v
                              GameService (Arseniy)
                                    │
                        ┌───────────┴───────────┐
                        v                       v
                  core (Andrey)            ai (Vlad)

Почему так: часть 3 («игра по сети») получается бесплатно — два браузера
подключаются к одному процессу и видят одну комнату. Никакого WS-протокола
писать не надо, NiceGUI его уже написал.

КООРДИНАТЫ — читать обязательно
-------------------------------
    Point(x, y), НЕ (row, col).
    (0, 0) — левый верхний узел. x вправо, y вниз.
    board[y][x] — строка y, столбец x.
    Поле N×N клеток = (N+1)×(N+1) узлов, координаты 0..N включительно.
    Клетка (cx, cy) — квадрат между узлами (cx,cy)..(cx+1,cy+1), cx,cy в 0..N-1.

В существующем `task_2/main2.py` используется (row, col) и `owner[y][x]` —
это ровно наоборот к `Point(x, y)`. При переносе кода это главный источник
багов. Везде ниже — только (x, y).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Literal, Protocol, Sequence

# ═══════════════════════════════════════════════════════════════════════════
# 1. БАЗОВЫЕ ТИПЫ
# ═══════════════════════════════════════════════════════════════════════════

Color = Literal["B", "R"]
"""B — чёрные (первый игрок), R — красные (второй)."""

Level = Literal["easy", "medium", "hard"]
"""Сложность ИИ, часть 4."""

CLI_MIN_SIZE = 1
"""Часть 1 (Codeforces): N от 1 до 20. Валидатор обязан принимать N=1."""

GAME_MIN_SIZE = 4
"""Часть 2: размер поля в приложении от 4 до 20."""

MAX_SIZE = 20

MAX_NAME_LENGTH = 32
"""Длина имени игрока. Общая для формы ввода и серверной валидации."""


@dataclass(frozen=True, slots=True, order=True)
class Point:
    """Узел сетки. Хешируемый, сравниваемый, годится в set и dict."""

    x: int
    y: int


@dataclass(frozen=True, slots=True)
class CellCoverage:
    """Сколько от клетки покрыто территорией.

    halves = 2 — клетка целиком внутри, halves = 1 — ровно половина
    (полигон разрезал клетку по диагонали).
    """

    x: int
    y: int
    halves: int  # 1 или 2


@dataclass(frozen=True, slots=True)
class Territory:
    """Захваченная территория.

    boundary — замкнутый обход по узлам, БЕЗ повтора первой точки в конце.
    area2 — удвоенная площадь (целое, формула Гаусса по модулю).
    cells — покрытые клетки, для отрисовки заливки и подсчёта очков.
    """

    owner: Color
    boundary: tuple[Point, ...]
    area2: int
    cells: tuple[CellCoverage, ...]


@dataclass(frozen=True, slots=True)
class Score:
    """Очки в половинах клетки. Иммутабельно — иначе снимок можно испортить.

    Обычная клетка: покрыта целиком = 2, половина = 1.
    Клетка с кладом: целиком = 10, половина = 4.
    На экран выводить score2.B / 2 и score2.R / 2.
    """

    B: int = 0
    R: int = 0

    def of(self, color: Color) -> int:
        return self.B if color == "B" else self.R


def cell_score2(is_gem: bool, halves: int) -> int:
    """Сколько очков (в половинах) даёт клетка.

    halves: 0 — не покрыта, 1 — половина, 2 — целиком.
    Клад НЕ умножается на 5: половина клада = 4, а не 5/2.
    """
    if halves <= 0:
        return 0
    if is_gem:
        return 4 if halves == 1 else 10
    return halves


@dataclass(frozen=True, slots=True)
class GameResult:
    reason: Literal["noMoves", "agreement"]
    winner: Color | Literal["draw"]
    score2: Score


@dataclass(frozen=True, slots=True)
class Turn:
    """ОДИН ход игрока, атомарно.

    Это ключевое упрощение: бэк не хранит «незавершённый ход». UI собирает
    клики у себя и присылает готовый Turn. Отмена хода = просто не отправлять.

    Варианты:
      Turn(place=p)                  — поставить точку и передать ход
      Turn(place=p, wall=(...))      — поставить точку и замкнуть стену
      Turn(wall=(...))               — стена от уже существующей своей точки
                                       (правило «не заметил раньше»)

    wall — замкнутый обход, первая точка НЕ повторяется в конце.
    Если place задан, wall[0] обязан быть равен place.
    """

    place: Point | None = None
    wall: tuple[Point, ...] | None = None


@dataclass(frozen=True, slots=True)
class GameState:
    """Полное состояние партии. Источник истины.

    Бэк хранит один экземпляр на комнату и отдаёт его копию в UI.
    """

    size: int
    board: tuple[tuple[Color | None, ...], ...]
    """board[y][x], размер (size+1)×(size+1). Только зафиксированные точки."""

    territories: tuple[Territory, ...]

    turn: Color
    """Чей ход сейчас."""

    turn_number: int
    """Номер хода с 1."""

    extra_turn: bool
    """Текущий ход выдан за построенную стену. Если да — второй подряд не даётся."""

    gems: frozenset[Point]
    """Клетки с кладами, координаты клетки (0..size-1)."""

    score2: Score
    """Очки в половинах клетки. См. cell_score2(). На экран: score2.of(c) / 2."""

    result: GameResult | None
    end_offer: Color | None
    """Кто предложил закончить. None — предложения нет."""

    turn_limit_ms: int | None
    """Длительность хода, заданная в настройках. None — таймер выключен.
    Хранится в состоянии, иначе apply_turn не может назначить дедлайн
    следующему игроку, не зная длительность."""

    deadline_ms: int | None
    """Абсолютное время (unix ms), когда истекает ход. None — таймер выключен.
    Вычисляется как now_ms + turn_limit_ms при каждой передаче хода."""

    revision: int
    """Растёт на 1 при каждом изменении. UI сравнивает, чтобы не рисовать старое."""


# ═══════════════════════════════════════════════════════════════════════════
# 2. ОШИБКИ
# ═══════════════════════════════════════════════════════════════════════════

# Шесть ошибок части 1. Порядок приоритета — ровно как в задании.
BOUNDARY_ERRORS = (
    "Not neighbors",
    "No point",
    "Different colors",
    "Self-intersection",
    "Duplicate",
    "Inside",
)

# Ошибки игрового хода (не из Codeforces).
TURN_ERRORS = (
    "outOfBounds",     # координата вне поля
    "occupied",        # узел уже занят
    "wrongColor",      # точка не того цвета / стена не из своих точек
    "wrongTurn",       # не твой ход
    "gameOver",        # партия закончена
    "pendingOffer",    # висит предложение о завершении
    "invalidWall",     # стена не проходит валидацию (см. BOUNDARY_ERRORS)
    "wallInsideOwn",   # стена заходит внутрь своей территории
    "wallInsideEnemy", # стена заходит на территорию соперника
    "staleRevision",   # клиент играет по устаревшему снимку
    "wrongActor",      # actor_id не участник комнаты
    "internalError",   # исключение в core/ai — игроку не показывать трейсбек
)


@dataclass(frozen=True, slots=True)
class BoundaryResult:
    """Результат проверки границы — ровно то, что печатает часть 1.

    ok=True  → color и captured_indices0 (0-based индексы территорий)
    ok=False → error из BOUNDARY_ERRORS
    """

    ok: bool
    error: str | None = None
    color: Color | None = None
    captured_indices0: tuple[int, ...] = ()
    """0-based, по возрастанию. В задании нумерация с 1 — не путать.
    Для печати использовать format_cf(), он прибавляет 1 сам."""


def format_cf(result: BoundaryResult) -> str:
    """Ровно те байты, которые ждёт Codeforces. Единственное место с +1.

    OK + пустой список  -> "OK\n\n"
    OK + [0, 2]         -> "OK\n1 3\n"
    ошибка              -> "Not neighbors\n"
    """
    if not result.ok:
        return f"{result.error}\n"
    numbers = " ".join(str(i + 1) for i in result.captured_indices0)
    return f"OK\n{numbers}\n"


@dataclass(frozen=True, slots=True)
class TurnResult:
    """Результат применения хода."""

    ok: bool
    state: GameState | None = None
    error: str | None = None


# ═══════════════════════════════════════════════════════════════════════════
# 3. ЧТО ПИШЕТ ANDREY — ЯДРО ПРАВИЛ
# ═══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True, slots=True)
class LegalTurn:
    """Результат поиска хода. См. CoreApi.find_legal_turn."""

    kind: Literal["found", "none", "unknown"]
    turn: Turn | None = None
    """Заполнено только при kind == "found"."""


@dataclass(frozen=True, slots=True)
class ExpiryResult:
    """Результат проверки дедлайна."""

    state: GameState
    expired: bool
    """True — ход был пропущен по времени и передан сопернику."""


class CoreApi(Protocol):
    """Чистые функции. Никакого I/O, времени, рандома, веба.

    Время приходит параметром now_ms — поэтому тесты детерминированы.
    """

    def validate_boundary(
        self,
        board: Sequence[Sequence[Color | None]],
        territories: Sequence[Territory],
        candidate: Sequence[Point],
    ) -> BoundaryResult:
        """Часть 1. Проверить границу новой территории.

        Принимает N от CLI_MIN_SIZE (1) до MAX_SIZE (20) — это НЕ то же
        самое, что GAME_MIN_SIZE. Консольная задача допускает поле 1×1.

        Порядок проверок строго: Not neighbors → No point → Different colors
        → Self-intersection → Duplicate → Inside. Каждая проверка проходит
        по ВСЕМУ контуру до перехода к следующей.

        captured_indices0 — территории, ЦЕЛИКОМ лежащие внутри candidate,
        0-based, по возрастанию. Цвет не влияет на попадание в список.
        Проверять включение НУЖНО ПО ПЛОЩАДИ, а не по вершинам: три вершины
        старого треугольника могут лежать на новой границе, а внутренность
        при этом снаружи.
        """
        ...

    def new_game(
        self,
        size: int,
        first: Color,
        gems: frozenset[Point],
        now_ms: int,
        turn_limit_ms: int | None,
    ) -> GameState:
        """Создать партию. first выбирается случайно вызывающим (бэк)."""
        ...

    def apply_turn(
        self,
        state: GameState,
        color: Color,
        turn: Turn,
        now_ms: int,
    ) -> TurnResult:
        """Применить ход. Не мутирует state — возвращает новое состояние.

        Обязан:
        - проверить, что color == state.turn
        - проверить легальность (координаты, цвет, соседство, валидация стены)
        - перекрасить точки внутри новой территории в свой цвет
        - удалить поглощённые территории (свои и чужие), добавить новую
        - пересчитать score2 с учётом кладов
        - выдать доп. ход, если стена построена и extra_turn был False
        - иначе передать ход сопернику и сбросить extra_turn
        - проверить, есть ли у следующего игрока ход; если нет — result
        - увеличить revision
        """
        ...

    def find_legal_turn(self, state: GameState, color: Color) -> LegalTurn:
        """Найти хоть один легальный ход. Три исхода, а не два.

        Почему не bool: на полном поле поиск цикла экспоненциален. Если
        вернуть False при исчерпании лимита, игра объявит ложный конец —
        хотя ход есть. Поэтому "не нашёл за отведённое время" и
        "доказанно нет хода" — РАЗНЫЕ ответы.

        found   — вот ход, он легален (проверен через validate_boundary)
        none    — доказанно нет хода (свободных узлов нет и циклов нет)
        unknown — лимит перебора исчерпан, ход может быть

        При unknown партия НЕ заканчивается: сервис продолжает поиск
        с большим лимитом или просит игрока сходить вручную.
        Тот же ход из found ИИ использует как резервный.
        """
        ...

    def expire_turn(self, state: GameState, now_ms: int) -> "ExpiryResult":
        """Проверить дедлайн. Граница: now_ms >= deadline_ms — истёк.

        Возвращает ExpiryResult, а не просто GameState: сервису нужно знать,
        случился ли пропуск, чтобы записать событие в историю и разослать
        обновление. При expired=False state — тот же объект.
        """
        ...


# ═══════════════════════════════════════════════════════════════════════════
# 4. ЧТО ПИШЕТ VLAD — ИИ
# ═══════════════════════════════════════════════════════════════════════════

class AiApi(Protocol):
    def choose_turn(
        self,
        state: GameState,
        color: Color,
        level: Level,
        budget_ms: int = 1000,
    ) -> Turn:
        """Выбрать ход за color. ГАРАНТИРОВАННО легальный.

        Предусловия (проверяет вызывающий, сервис):
          - партия идёт (state.result is None)
          - state.turn == color
          - ход существует (core.find_legal_turn не вернул "none")
        Если предусловия нарушены — поведение не определено, сервис обязан
        не вызывать.

        Требования:
        - вернуть за время <= budget_ms (мягкий лимит, но не зависать)
        - всегда иметь резервный ход: если есть свободный узел —
          Turn(place=первый свободный); иначе первый найденный цикл
        - не объявлять конец игры из-за исчерпания бюджета
        - level переключается ВО ВРЕМЯ партии, поэтому функция вызывается
          заново на каждый ход с актуальным level
        - никакого глобального состояния между вызовами (деморежим гоняет
          два ИИ в одном процессе)

        easy   — случайный легальный ход
        medium — короткие циклы + постановки рядом со своими точками
        hard   — то же + большие контуры + перехват кладов + минимакс
                 (соперник отвечает лучшим из найденных)
        """
        ...


# ═══════════════════════════════════════════════════════════════════════════
# 5. ЧТО ПИШЕТ ARSENIY И ВЫЗЫВАЕТ GRISHA — СЕРВИС
# ═══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True, slots=True)
class Player:
    id: str      # стабильный, из токена браузера
    name: str    # подпись, 1..32 символа


GameMode = Literal["local", "network", "vs_ai", "demo"]
"""local   — два человека за одним компьютером (часть 2)
network — два человека по сети (часть 3)
vs_ai   — человек против компьютера (часть 4)
demo    — компьютер сам с собой (часть 5.6)"""


@dataclass(frozen=True, slots=True)
class GameSettings:
    """Настройки партии. Одно место, где задаётся всё перед стартом."""

    size: int = 10
    gems_count: int = 0
    turn_limit_ms: int | None = None
    """Таймер на ход, часть 5.1. None — без ограничения."""

    first: Color | None = None
    """Кто ходит первым. None — выбрать случайно (часть 3.2)."""


@dataclass(frozen=True, slots=True)
class Room:
    """Комната = одна партия."""

    id: str
    mode: GameMode
    """Режим определяет, кто может управлять цветами и попадает ли
    партия в историю и рейтинг. В рейтинг идут только network."""

    host: Player
    guest: Player | None
    settings: GameSettings
    gems: frozenset[Point]
    state: GameState | None
    """None, пока партия не началась (network: ждём второго игрока)."""

    colors: dict[Color, Player | None]
    """Кто за какой цвет. None — за этот цвет играет компьютер
    (режимы vs_ai и demo), конкретного Player нет.

    В local и network оба значения — Player.
    Назначается при старте, случайно, если settings.first не задан."""

    ai_levels: dict[Color, Level | None]
    """Для vs_ai и demo: уровень ИИ за этот цвет. None — человек."""


@dataclass(frozen=True, slots=True)
class RoomInfo:
    """Для списка игр, ожидающих второго игрока (часть 3.1)."""

    id: str
    host_name: str
    size: int
    turn_limit_ms: int | None


@dataclass(frozen=True, slots=True)
class HistoryEntry:
    """Часть 5.3: когда, кто с кем и с каким результатом."""

    game_id: str
    players: dict[Color, Player]
    started_at_ms: int
    ended_at_ms: int
    result: GameResult
    mode: GameMode = "network"
    """Режим партии. В историю пишутся только network, но поле нужно,
    чтобы отличать записи при чтении старого файла и при отладке."""


@dataclass(frozen=True, slots=True)
class RankingRow:
    """Часть 5.4. Победа 3, ничья 1, поражение 0."""

    player: Player
    wins: int
    draws: int
    losses: int
    points: int


class GameService(Protocol):
    """Всё, что нужно UI. Вызывается напрямую из NiceGUI-страниц.

    Все методы потокобезопасны (или UI их сериализует — решает Arseniy).
    Ошибки не бросают исключений: возвращают TurnResult(ok=False) или None.
    """

    # --- старт четырёх режимов. Ровно один метод на режим ---
    async def start_local(self, first: Player, second: Player, settings: GameSettings) -> Room:
        """Часть 2. Два человека за одним компьютером.

        Партия начинается сразу, оба цвета управляются из одной вкладки.
        В сетевое лобби НЕ публикуется, в историю НЕ пишется.
        """
        ...

    async def create_room(self, host: Player, settings: GameSettings) -> Room:
        """Часть 3.1. Создать сетевую игру, ждать второго.

        Партия не начата (state=None), комната видна в list_rooms().
        """
        ...

    async def join_room(self, room_id: str, guest: Player) -> Room | None:
        """Часть 3.1. Занять второе место. None — места нет или комнаты нет.

        Здесь же назначаются цвета (случайно, если settings.first is None)
        и создаётся state. После этого комната уходит из лобби.
        """
        ...

    async def start_vs_ai(
        self, human: Player, human_color: Color, level: Level, settings: GameSettings
    ) -> Room:
        """Часть 4. Человек против компьютера. Партия начинается сразу."""
        ...

    async def start_demo(
        self, black_level: Level, red_level: Level, settings: GameSettings
    ) -> Room:
        """Часть 5.6. Компьютер сам с собой, разные стратегии за цвета."""
        ...

    def list_rooms(self) -> list[RoomInfo]: ...

    def get_room(self, room_id: str) -> Room | None: ...

    # --- игра ---
    async def submit_turn(
        self,
        room_id: str,
        actor_id: str,
        expected_revision: int,
        turn: Turn,
    ) -> TurnResult:
        """Применить ход. actor_id — из серверной сессии, НЕ из формы.

        Почему actor_id, а не color: иначе клиент может прислать чужой цвет
        и сыграть за соперника. Сервис сам определяет цвет по actor_id.

        Почему expected_revision: клиент собрал черновик по снимку revision=N.
        Если состояние уже N+1 (соперник успел, или истёк таймер), ход
        отклоняется с error="staleRevision" — иначе два клика по старому
        экрану дадут два хода.

        Порядок проверок внутри, под одной блокировкой комнаты:
          1. комната существует, партия идёт
          2. истёк ли дедлайн -> применить expire_turn ДО проверки хода
          3. actor_id — участник этой комнаты, его цвет == state.turn
          4. expected_revision == state.revision
          5. core.apply_turn
        """
        ...

    async def expire_if_needed(self, room_id: str, now_ms: int) -> GameState | None:
        """Вызывать из серверного таймера. Передаёт ход, если время вышло.

        None — ничего не изменилось.
        """
        ...

    # --- досрочное завершение, часть 3.3 ---
    async def offer_end(self, room_id: str, actor_id: str, expected_revision: int) -> TurnResult:
        """Предложить закончить. Отклонить, если предложение уже висит."""
        ...

    async def answer_end(
        self, room_id: str, actor_id: str, expected_revision: int, accept: bool
    ) -> TurnResult:
        """Ответить на предложение. Отвечать может ТОЛЬКО соперник автора."""
        ...

    async def resign(self, room_id: str, actor_id: str, expected_revision: int) -> TurnResult:
        """Сдаться: завершить партию сразу, без подтверждения соперника.

        Нужно там, где подтверждать некому — против компьютера. В игре двух
        людей используется offer_end/answer_end (часть 3.3).
        """
        ...

    # --- режим против компьютера, часть 4 ---
    async def set_ai_level(
        self, room_id: str, color: Color, level: Level | None
    ) -> None:
        """None — за этот цвет играет человек. Меняется во время партии.

        Асинхронный: берёт блокировку комнаты, иначе гонка с play_ai_turn,
        который читает уровень в момент раздумий.
        """
        ...

    async def play_ai_turn(self, room_id: str, color: Color) -> TurnResult:
        """Сходить за ИИ. Только если ai_levels[color] is not None.

        Иначе error="wrongTurn" — за человеческую сторону ИИ не играет.
        Поиск хода выполнять вне event loop, при возврате сверить revision.
        """
        ...

    # --- история и рейтинг, части 5.3–5.5 ---
    def history(self) -> list[HistoryEntry]: ...

    def ranking(self) -> list[RankingRow]: ...

    def replay(self, game_id: str) -> list[GameState]:
        """Кадры партии по порядку. Кадр 0 — старт, дальше после каждого хода."""
        ...


# ═══════════════════════════════════════════════════════════════════════════
# 6. ЧТО НУЖНО ОТ GRISHA — ЧТО ОН ВЫЗЫВАЕТ
# ═══════════════════════════════════════════════════════════════════════════

"""
Grisha получает объект `service: GameService` и рисует по `GameState`.

Доска: для каждой клетки из territory.cells залить цветом владельца
с прозрачностью, halves=1 — залить только половину (треугольник).
Стены: territory.boundary — ломаная по узлам, жирная линия.
Точки: board[y][x] — кружки цветов.
Клады: state.gems — значок в клетке.
Черновик хода UI хранит У СЕБЯ (список кликов) и отправляет одним Turn.

Что Grisha НЕ делает:
- не проверяет правила (это core)
- не считает очки (это core)
- не решает, чей ход (это state.turn)
- не хранит состояние партии (это service)
"""


# ═══════════════════════════════════════════════════════════════════════════
# 7. МИНИМАЛЬНЫЙ ПРИМЕР ДЛЯ ВСЕХ
# ═══════════════════════════════════════════════════════════════════════════

def example_flow(core: CoreApi, ai: AiApi, service: GameService) -> None:
    """Показывает, как четверо стыкуются. Это не рабочий код, а шпаргалка."""

    host = Player(id="a" * 64, name="Arseniy")
    guest = Player(id="b" * 64, name="Grisha")

    # --- часть 2: два человека за одним компьютером ---
    local = service.start_local(host, guest, GameSettings(size=10, gems_count=3))
    assert local.state is not None

    # --- часть 3: сеть ---
    room = service.create_room(host, GameSettings(size=10, gems_count=0))
    assert room.state is None                      # ждём второго
    room = service.join_room(room.id, guest)
    assert room is not None and room.state is not None

    # Гриша: кликнул (3,4), потом (4,4), (4,5), (3,5) и снова (3,4)
    #        → UI собрал Turn и отправил. actor_id из сессии, не из формы.
    actor = room.colors["B"] if room.state.turn == "B" else room.colors["R"]
    wall = (Point(3, 4), Point(4, 4), Point(4, 5), Point(3, 5))
    result = service.submit_turn(
        room.id, actor.id, room.state.revision, Turn(place=Point(3, 4), wall=wall)
    )
    assert result.ok, result.error

    # --- часть 4: против компьютера ---
    vs_ai = service.start_vs_ai(host, "B", "hard", GameSettings(size=8))
    service.play_ai_turn(vs_ai.id, "R")            # ИИ за красных

    # --- часть 5.6: демо, разные стратегии за цвета ---
    demo = service.start_demo("easy", "hard", GameSettings(size=6))
    service.play_ai_turn(demo.id, demo.state.turn)  # type: ignore[union-attr]

    # --- Андрей: проверить границу как в Codeforces ---
    verdict = core.validate_boundary(
        board=result.state.board if result.state else (),
        territories=result.state.territories if result.state else (),
        candidate=wall,
    )
    print(format_cf(verdict))                      # единственное место с +1

    # --- Влад: ИИ выбирает ход ---
    if result.ok and result.state is not None:
        turn = ai.choose_turn(result.state, "R", "medium", budget_ms=500)
        service.submit_turn(room.id, guest.id, result.state.revision, turn)


# ═══════════════════════════════════════════════════════════════════════════
# 8. ГРАНИЦЫ ОТВЕТСТВЕННОСТИ
# ═══════════════════════════════════════════════════════════════════════════

"""
Andrey  — core/: geometry.py, boundary.py, game.py, score.py, legal.py
          НЕ трогает: веб, NiceGUI, файлы, время, рандом.
          Отвечает за: часть 1 целиком, правила захвата, подсчёт очков.

Vlad    — ai/: strategies.py
          НЕ трогает: core (только вызывает), веб, UI.
          Отвечает за: часть 4, часть 5.6 (деморежим использует ту же функцию).

Arseniy — app/: main.py (FastAPI), service.py, storage.py, rooms.py
          НЕ трогает: правила (вызывает core), вёрстку (отдаёт данные Grisha).
          Отвечает за: части 3.1–3.3, 5.1 (таймер), 5.3–5.5 (история, рейтинг).

Grisha  — ui/: pages/*.py, components/board.py
          НЕ трогает: правила, очки, состояние партии.
          Отвечает за: часть 2 (весь UI), экраны частей 3–5.

Точки стыка (единственные места, где можно сломать друг друга):
  1. Этот файл contracts.py — менять только по согласию.
  2. core.apply_turn — Arseniy вызывает, Andrey реализует.
  3. ai.choose_turn — Arseniy вызывает, Vlad реализует.
  4. GameService — Grisha вызывает, Arseniy реализует.
"""

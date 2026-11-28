"""Лобби: выбор режима, сетевые комнаты, история, рейтинг."""

from __future__ import annotations

from datetime import datetime

from nicegui import ui

from contracts.contracts import GameService, GameSettings, Player
from ui import theme
from ui.components.shell import page
from ui.state import actor_for_join, get_current_player, set_actor_id, set_player_name


def render_lobby_page(service: GameService) -> None:
    player = get_current_player()

    def rename(value: str, notify: bool = True) -> None:
        nonlocal player
        player = set_player_name(value)
        if notify:
            ui.notify(f"Имя сохранено: {player.name}", type="positive")

    with page(player, on_name_change=rename):
        _hero(service)
        _tabs(service, player)


# ─────────────────────────── шапка ───────────────────────────

def _hero(service: GameService) -> None:
    rooms = len(service.list_rooms())
    games = len(service.history())

    with ui.element("div").classes("hb-hero"):
        with ui.element("div").classes("hb-hero-left"):
            ui.html('<h1 class="hb-h1">Захват<br>территории</h1>')
            ui.html(
                '<p class="hb-lead">Ставьте точки в узлах сетки и замыкайте стены '
                "через свои точки — всё, что окажется внутри, станет вашей "
                "<b>территорией</b>. Побеждает тот, у кого больше площадь.</p>"
            )
            with ui.element("div").classes("hb-stats"):
                _stat(str(rooms), "открытых комнат")
                _stat(str(games), "партий в истории")
                _stat("4–20", "размер поля")

        with ui.element("div").classes("hb-hero-art"):
            ui.html(theme.hero_board_svg())


def _stat(value: str, key: str) -> None:
    with ui.element("div").classes("hb-stat"):
        ui.html(f'<div class="hb-stat-value">{value}</div>')
        ui.html(f'<div class="hb-stat-key">{key}</div>')


# ─────────────────────────── вкладки ───────────────────────────

def _tabs(service: GameService, player: Player) -> None:
    with ui.tabs().classes("hb-tabs") as tabs:
        tab_play = ui.tab("play", label="Режимы игры")
        tab_net = ui.tab("network", label="Сетевые комнаты")
        tab_hist = ui.tab("history", label="История")
        tab_rank = ui.tab("ranking", label="Рейтинг")

    with ui.tab_panels(tabs, value="play").classes("hb-panels"):
        with ui.tab_panel(tab_play).classes("hb-panel"):
            _modes(service, player)
        with ui.tab_panel(tab_net).classes("hb-panel"):
            _network(service, player)
        with ui.tab_panel(tab_hist).classes("hb-panel"):
            _history(service)
        with ui.tab_panel(tab_rank).classes("hb-panel"):
            _ranking(service)


# ─────────────────────────── режимы ───────────────────────────

def _modes(service: GameService, player: Player) -> None:
    with ui.element("div").classes("hb-mode-grid"):
        _local_card(service, player)
        _ai_card(service, player)
        _demo_card(service)


def _card(num: str, icon: str, title: str, desc: str):
    """Карточка режима. Возвращает контейнер тела."""
    card = ui.element("div").classes("hb-mode-card")
    with card:
        with ui.element("div").classes("hb-mode-head"):
            ui.html(f'<span class="hb-mode-num">{num}</span>')
            with ui.element("div").classes("hb-mode-icon"):
                ui.icon(icon).style("font-size:17px")
        ui.html(f'<h3 class="hb-mode-title">{title}</h3>')
        ui.html(f'<p class="hb-mode-desc">{desc}</p>')
        body = ui.element("div").classes("hb-mode-body")
    return body


def _row(label: str):
    """Строка настройки: подпись слева, контрол справа."""
    row = ui.element("div").classes("hb-set")
    with row:
        ui.html(f'<span class="hb-set-label">{label}</span>')
    return row


def _local_card(service: GameService, player: Player) -> None:
    body = _card("02", "groups", "Два игрока за одним ПК",
                 "Классический hotseat: ходите по очереди за одним экраном.")

    with body:
        with _row("Поле"):
            size = ui.number(value=8, min=4, max=20, step=1, format="%d") \
                .props("dense borderless dark").style("width:74px")
        with _row("Клады"):
            gems = ui.select({0: "нет", 3: "3", 6: "6"}, value=0) \
                .props("dense borderless dark").style("width:96px")
        with _row("Таймер"):
            timer = ui.select({None: "∞", 15000: "15с", 30000: "30с", 60000: "60с"},
                              value=30000).props("dense borderless dark").style("width:96px")

        async def start() -> None:
            settings = GameSettings(
                size=int(size.value or 8),
                gems_count=int(gems.value or 0),
                turn_limit_ms=timer.value,
            )
            second = Player(id="local_guest", name="Игрок 2")
            room = await service.start_local(player, second, settings)
            set_actor_id(player.id)
            ui.navigate.to(f"/game/{room.id}")

        ui.button("Начать партию", icon="play_arrow", on_click=start) \
            .props("unelevated no-caps").classes("hb-btn w-full") \
            .style("background:#2FD46B;color:#04170B")


def _ai_card(service: GameService, player: Player) -> None:
    body = _card("04", "smart_toy", "Против компьютера",
                 "Три стратегии ИИ, сложность можно менять прямо в партии.")

    with body:
        with _row("Сложность"):
            level = ui.select({"easy": "простой", "medium": "средний", "hard": "сложный"},
                              value="medium").props("dense borderless dark").style("width:96px")
        with _row("Ваш цвет"):
            color = ui.select({"B": "чёрные", "R": "красные"}, value="B") \
                .props("dense borderless dark").style("width:96px")
        with _row("Поле"):
            size = ui.number(value=8, min=4, max=20, step=1, format="%d") \
                .props("dense borderless dark").style("width:74px")

        async def start() -> None:
            settings = GameSettings(size=int(size.value or 8), gems_count=0, turn_limit_ms=None)
            room = await service.start_vs_ai(
                human=player, human_color=color.value, level=level.value, settings=settings,
            )
            set_actor_id(player.id)
            ui.navigate.to(f"/game/{room.id}")

        ui.button("Играть с ИИ", icon="play_arrow", on_click=start) \
            .props("unelevated no-caps").classes("hb-btn hb-btn-ghost w-full")


def _demo_card(service: GameService) -> None:
    body = _card("05.6", "visibility", "Деморежим",
                 "Компьютер играет сам с собой: разные стратегии за каждый цвет.")

    with body:
        with _row("Чёрные"):
            black = ui.select({"easy": "easy", "medium": "medium", "hard": "hard"},
                              value="easy").props("dense borderless dark").style("width:96px")
        with _row("Красные"):
            red = ui.select({"easy": "easy", "medium": "medium", "hard": "hard"},
                            value="hard").props("dense borderless dark").style("width:96px")
        with _row("Поле"):
            size = ui.number(value=6, min=4, max=20, step=1, format="%d") \
                .props("dense borderless dark").style("width:74px")

        async def start() -> None:
            settings = GameSettings(size=int(size.value or 6), gems_count=0, turn_limit_ms=None)
            room = await service.start_demo(
                black_level=black.value, red_level=red.value, settings=settings,
            )
            ui.navigate.to(f"/game/{room.id}")

        ui.button("Запустить демо", icon="smart_display", on_click=start) \
            .props("unelevated no-caps").classes("hb-btn hb-btn-ghost w-full")


# ─────────────────────────── сеть ───────────────────────────

def _network(service: GameService, player: Player) -> None:
    with ui.element("div").classes("hb-section-head"):
        with ui.element("div"):
            ui.html('<h2 class="hb-section-title">Открытые комнаты</h2>')
            ui.html('<p class="hb-section-sub">Ждут второго игрока</p>')
        with ui.element("div").classes("flex gap-2"):
            ui.button("Обновить", icon="refresh", on_click=lambda: refresh()) \
                .props("flat no-caps dense").classes("hb-btn hb-btn-ghost")
            ui.button("Создать", icon="add", on_click=lambda: dialog.open()) \
                .props("unelevated no-caps dense").classes("hb-btn") \
                .style("background:#2FD46B;color:#04170B")

    container = ui.element("div").classes("hb-room-list")

    def refresh() -> None:
        container.clear()
        rooms = service.list_rooms()
        with container:
            if not rooms:
                ui.html('<div class="hb-empty">Пока никто не ждёт соперника.<br>'
                        "Создайте комнату — она появится здесь.</div>")
                return
            for r in rooms:
                _room_row(service, player, r)

    with ui.dialog() as dialog, ui.card().style("width:360px"):
        ui.html('<h3 class="hb-section-title" style="margin-bottom:14px">Новая комната</h3>')
        with _row("Поле"):
            size = ui.number(value=10, min=4, max=20, step=1, format="%d") \
                .props("dense borderless dark").style("width:74px")
        with _row("Клады"):
            gems = ui.select({0: "нет", 3: "3", 5: "5"}, value=0) \
                .props("dense borderless dark").style("width:96px")
        with _row("Таймер"):
            timer = ui.select({None: "∞", 15000: "15с", 30000: "30с", 60000: "60с"},
                              value=30000).props("dense borderless dark").style("width:96px")

        async def create() -> None:
            settings = GameSettings(
                size=int(size.value or 10),
                gems_count=int(gems.value or 0),
                turn_limit_ms=timer.value,
            )
            room = await service.create_room(player, settings)
            set_actor_id(player.id)
            dialog.close()
            ui.navigate.to(f"/game/{room.id}")

        with ui.element("div").classes("flex justify-end gap-2 mt-4 w-full"):
            ui.button("Отмена", on_click=dialog.close).props("flat no-caps dense").classes("hb-btn")
            ui.button("Создать", on_click=create).props("unelevated no-caps dense") \
                .classes("hb-btn").style("background:#2FD46B;color:#04170B")

    refresh()


def _room_row(service: GameService, player: Player, r) -> None:
    with ui.element("div").classes("hb-room"):
        with ui.element("div").classes("hb-room-main"):
            with ui.element("div").classes("hb-mode-icon"):
                ui.icon("wifi").style("font-size:16px")
            with ui.element("div").classes("flex flex-col gap-1"):
                with ui.element("div").classes("flex items-center gap-2"):
                    ui.html(f'<span class="hb-room-id">{r.id}</span>')
                    ui.html(f'<span class="hb-room-meta">{r.size}×{r.size}</span>')
                    limit = f"{r.turn_limit_ms // 1000}с" if r.turn_limit_ms else "∞"
                    ui.html(f'<span class="hb-room-meta">{limit}</span>')
                ui.html(f'<span class="hb-room-host">создал {r.host_name}</span>')

        async def join() -> None:
            # Свою комнату занимаем вторым местом, чужую — как есть.
            room_obj = service.get_room(r.id)
            guest = actor_for_join(room_obj) if room_obj is not None else player
            joined = await service.join_room(r.id, guest)
            if joined is None:
                ui.notify("Комната уже занята", type="warning")
            else:
                set_actor_id(guest.id)
                ui.navigate.to(f"/game/{r.id}")

        ui.button("Войти", on_click=join).props("unelevated no-caps dense") \
            .classes("hb-btn").style("background:#1E2733;color:#E9EFF7")


# ─────────────────────────── история ───────────────────────────

def _when(started_ms: int, ended_ms: int) -> str:
    """Когда играли: дата и время начала, плюс длительность.

    Часть 5.3 требует «когда, кто, с кем и с каким результатом». Время
    в HistoryEntry хранится как unix ms; 0 значит «не записано».
    """
    if not started_ms:
        return "—"
    started = datetime.fromtimestamp(started_ms / 1000)
    text = started.strftime("%d.%m %H:%M")
    if ended_ms and ended_ms > started_ms:
        minutes = int((ended_ms - started_ms) / 60000)
        text += f" · {minutes} мин" if minutes else " · <1 мин"
    return text


def _history(service: GameService) -> None:
    with ui.element("div").classes("hb-section-head"):
        with ui.element("div"):
            ui.html('<h2 class="hb-section-title">История партий</h2>')
            ui.html('<p class="hb-section-sub">Только сетевые игры двух людей</p>')

    games = service.history()
    if not games:
        ui.html('<div class="hb-empty">История пуста.<br>'
                "Сыграйте сетевую партию — она появится здесь.</div>")
        return

    columns = [
        {"name": "when", "label": "Когда", "field": "when", "align": "left"},
        {"name": "players", "label": "Игроки", "field": "players", "align": "left"},
        {"name": "score", "label": "Счёт", "field": "score", "align": "center"},
        {"name": "winner", "label": "Итог", "field": "winner", "align": "center"},
        {"name": "action", "label": "", "field": "id", "align": "right"},
    ]
    rows = []
    for g in games:
        b = g.players.get("B")
        r = g.players.get("R")
        w = g.result.winner
        rows.append({
            "id": g.game_id,
            "when": _when(g.started_at_ms, g.ended_at_ms),
            "players": f"{b.name if b else '—'} / {r.name if r else '—'}",
            "score": f"{g.result.score2.B / 2:.1f} : {g.result.score2.R / 2:.1f}",
            "winner": "ничья" if w == "draw" else ("чёрные" if w == "B" else "красные"),
        })

    table = ui.table(columns=columns, rows=rows, row_key="id").classes("hb-table") \
        .props("flat dark separator=none")
    table.add_slot("body-cell-action", """
        <q-td :props="props" class="text-right">
          <q-btn dense flat no-caps color="primary" icon="movie" label="Повтор"
                 @click="$parent.$emit('replay', props.row.id)" />
        </q-td>
    """)
    table.on("replay", lambda e: ui.navigate.to(f"/replay/{e.args}"))


# ─────────────────────────── рейтинг ───────────────────────────

def _ranking(service: GameService) -> None:
    with ui.element("div").classes("hb-section-head"):
        with ui.element("div"):
            ui.html('<h2 class="hb-section-title">Рейтинг</h2>')
            ui.html('<p class="hb-section-sub">Победа 3 · ничья 1 · поражение 0</p>')

    rows_data = service.ranking()
    if not rows_data:
        ui.html('<div class="hb-empty">Рейтинг формируется по сетевым партиям.</div>')
        return

    columns = [
        {"name": "place", "label": "#", "field": "place", "align": "center"},
        {"name": "name", "label": "Игрок", "field": "name", "align": "left"},
        {"name": "wins", "label": "Побед", "field": "wins", "align": "center"},
        {"name": "draws", "label": "Ничьих", "field": "draws", "align": "center"},
        {"name": "losses", "label": "Поражений", "field": "losses", "align": "center"},
        {"name": "points", "label": "Очки", "field": "points", "align": "center"},
    ]
    rows = [
        {
            "place": i + 1,
            "name": row.player.name,
            "wins": row.wins,
            "draws": row.draws,
            "losses": row.losses,
            "points": row.points,
        }
        for i, row in enumerate(rows_data)
    ]
    ui.table(columns=columns, rows=rows, row_key="name").classes("hb-table") \
        .props("flat dark separator=none hide-bottom")
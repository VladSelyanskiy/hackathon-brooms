"""Экран партии: доска, черновик хода, счёт, таймер, управление.

Правил здесь нет. UI собирает клики в один Turn и отправляет сервису;
легальность проверяет core на сервере.

Модель черновика повторяет контракт Turn:
    place            — поставить точку
    place + wall     — поставить точку и замкнуть стену от неё
    wall             — стена от уже стоящей своей точки
Поэтому стена всегда начинается с place, если place задан.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import replace

from nicegui import ui

from contracts.contracts import (
    Color,
    GameService,
    GameState,
    Point,
    Room,
    Turn,
)
from ui.components.board import BoardView
from ui.components.shell import page
from ui.state import get_actor, get_actor_id

POLL_S = 0.2
COLOR_NAME = {"B": "Чёрные", "R": "Красные"}


def render_game_page(service: GameService, room_id: str) -> None:
    """Точка входа страницы. Асинхронная: нужен tab-storage игрока."""
    ui.timer(0.01, lambda: _boot(service, room_id), once=True)


async def _boot(service: GameService, room_id: str) -> None:
    # app.storage.tab доступен только после подключения клиента.
    await ui.context.client.connected(timeout=5)
    me = get_actor()

    room = service.get_room(room_id)
    if room is None:
        _not_found(room_id)
        return

    with page(me, back_to="/"):
        if room.state is None:
            _waiting(service, room_id)
        else:
            _Game(service, room_id, me)


# ─────────────────────────── заглушки ───────────────────────────

def _not_found(room_id: str) -> None:
    with ui.element("div").classes("hb-app"):
        with ui.element("div").classes("hb-main hb-center"):
            ui.html('<div class="hb-empty" style="max-width:420px">'
                    f"Комната <b>{room_id}</b> не найдена.<br>"
                    "Возможно, она уже завершена и удалена.</div>")
            ui.button("В лобби", on_click=lambda: ui.navigate.to("/")) \
                .props("unelevated no-caps").classes("hb-btn") \
                .style("background:#2FD46B;color:#04170B")


def _waiting(service: GameService, room_id: str) -> None:
    with ui.element("div").classes("hb-main hb-center"):
        with ui.element("div").classes("hb-wait"):
            ui.spinner(size="28px", color="primary")
            ui.html('<div class="hb-wait-title">Ждём соперника</div>')
            ui.html('<div class="hb-wait-sub">Комната создана. Передайте номер '
                    "второму игроку — он войдёт из лобби.</div>")
            with ui.element("div").classes("hb-wait-code"):
                ui.html(f'<span class="hb-mono">{room_id}</span>')
            ui.button("Скопировать", icon="content_copy",
                      on_click=lambda: _copy(room_id)) \
                .props("flat no-caps dense").classes("hb-btn hb-btn-ghost")

    async def watch() -> None:
        """Партия началась — перезагружаем страницу в режим игры."""
        room = service.get_room(room_id)
        if room is not None and room.state is not None:
            ui.navigate.reload()

    ui.timer(1.0, watch)


def _copy(text: str) -> None:
    ui.clipboard.write(text)
    ui.notify("Номер комнаты скопирован", type="positive")


# ─────────────────────────── партия ───────────────────────────

class _Game:
    """Состояние одной открытой страницы партии."""

    def __init__(self, service: GameService, room_id: str, me) -> None:
        self.service = service
        self.room_id = room_id
        self.me = me
        self.room: Room = service.get_room(room_id)  # type: ignore[assignment]

        self.place: Point | None = None
        self.wall: list[Point] = []
        self.seen_revision = -1
        self.ai_busy = False
        self.finished_shown = False

        self._build()
        self.sync()
        ui.timer(POLL_S, self.tick)

    # ── кто чем управляет ──────────────────────────────────────

    def my_colors(self) -> set[Color]:
        """Цвета, которыми я вправе ходить с этой вкладки."""
        mode = self.room.mode
        if mode == "local":
            return {"B", "R"}
        if mode in ("vs_ai", "network"):
            actor = get_actor_id()
            return {c for c, p in self.room.colors.items() if p is not None and p.id == actor}
        return set()

    def actor_for(self, color: Color) -> str | None:
        """actor_id для хода этим цветом. None — ходить некому (ИИ/наблюдатель)."""
        player = self.room.colors.get(color)
        if player is None:
            return None
        if self.room.mode == "local":
            return player.id
        if player.id == get_actor_id():
            return player.id
        return None

    def is_my_turn(self) -> bool:
        state = self.room.state
        if state is None or state.result is not None:
            return False
        return state.turn in self.my_colors()

    # ── разметка ───────────────────────────────────────────────

    def _build(self) -> None:
        state = self.room.state
        assert state is not None
        self.view = BoardView(state.size)

        with ui.element("div").classes("hb-game"):
            # левая колонка — доска
            with ui.element("div").classes("hb-game-board"):
                with ui.element("div").classes("hb-game-head"):
                    ui.html(f'<span class="hb-game-mode">{self._mode_label()}</span>')
                    ui.html(f'<span class="hb-game-room">{self.room_id}</span>')
                self.board = ui.interactive_image(
                    cross=False, on_mouse=self._on_click, events=["click"],
                ).classes("hb-board")
                with ui.element("div").classes("hb-draft"):
                    self.draft_hint = ui.html("")
                    with ui.element("div").classes("flex gap-2"):
                        self.btn_submit = ui.button(
                            "Завершить ход", icon="check", on_click=self._submit,
                        ).props("unelevated no-caps dense").classes("hb-btn") \
                            .style("background:#2FD46B;color:#04170B")
                        self.btn_reset = ui.button(
                            "Сбросить", icon="undo", on_click=self._reset,
                        ).props("flat no-caps dense").classes("hb-btn hb-btn-ghost")

            # правая колонка — панель
            with ui.element("div").classes("hb-game-side"):
                self._score_panel()
                self._turn_panel()
                self._players_panel()
                self._actions_panel()

        self.overlay = ui.element("div").classes("hb-overlay")
        self.overlay.set_visibility(False)

    def _mode_label(self) -> str:
        return {
            "local": "Два игрока за одним ПК",
            "network": "Сетевая игра",
            "vs_ai": "Против компьютера",
            "demo": "Демонстрация",
        }.get(self.room.mode, self.room.mode)

    def _score_panel(self) -> None:
        with ui.element("div").classes("hb-panel-card"):
            with ui.element("div").classes("hb-score-row"):
                with ui.element("div").classes("hb-score-item"):
                    ui.html('<span class="hb-score-dot" style="background:#E9EFF7"></span>'
                            '<span class="hb-score-key">Чёрные</span>')
                    self.score_b = ui.html('<span class="hb-score-val">0</span>')
                with ui.element("div").classes("hb-score-item"):
                    ui.html('<span class="hb-score-dot" style="background:#FF5A5A"></span>'
                            '<span class="hb-score-key">Красные</span>')
                    self.score_r = ui.html('<span class="hb-score-val">0</span>')
            self.bar = ui.html("")

    def _turn_panel(self) -> None:
        with ui.element("div").classes("hb-panel-card"):
            self.turn_line = ui.html("")
            self.timer_line = ui.html("")
            self.extra_line = ui.html("")
            self.offer_banner = ui.element("div").classes("hb-offer")
            self.offer_banner.set_visibility(False)
            with self.offer_banner:
                self.offer_text = ui.html("")
                with ui.element("div").classes("flex gap-2 mt-2"):
                    self.btn_accept = ui.button("Принять", on_click=lambda: self._answer(True)) \
                        .props("unelevated no-caps dense").classes("hb-btn") \
                        .style("background:#2FD46B;color:#04170B")
                    ui.button("Отклонить", on_click=lambda: self._answer(False)) \
                        .props("flat no-caps dense").classes("hb-btn hb-btn-ghost")

    def _players_panel(self) -> None:
        with ui.element("div").classes("hb-panel-card"):
            ui.html('<div class="hb-panel-title">Игроки</div>')
            self.players_box = ui.html("").classes("hb-players")

    def _actions_panel(self) -> None:
        with ui.element("div").classes("hb-panel-card"):
            ui.html('<div class="hb-panel-title">Управление</div>')
            self.ai_box = ui.element("div").classes("hb-ai-box")
            self.ai_box.set_visibility(self.room.mode == "vs_ai")
            with self.ai_box:
                ui.html('<div class="hb-set-label" style="margin-bottom:6px">Сложность ИИ</div>')
                ui.select(
                    {"easy": "простой", "medium": "средний", "hard": "сложный"},
                    value=self._current_ai_level(), on_change=self._change_level,
                ).props("dense borderless dark").classes("w-full")

            self.demo_box = ui.element("div").classes("hb-ai-box")
            self.demo_box.set_visibility(self.room.mode == "demo")
            with self.demo_box:
                ui.html('<div class="hb-set-label" style="margin-bottom:6px">Скорость</div>')
                ui.slider(min=200, max=2000, step=100, value=700,
                          on_change=lambda e: setattr(self, "demo_speed", int(e.value))) \
                    .props("label-always color=primary").classes("w-full")
            self.demo_speed = 700

            # Досрочное завершение: часть 2.6 и 3.3 задания.
            # В сети и локально — предложение с подтверждением соперника,
            # против компьютера — сразу сдача (ИИ подтвердить не может).
            self.offer_btn = ui.button(
                "Сдаться" if self.room.mode == "vs_ai" else "Предложить завершение",
                icon="handshake", on_click=self._offer,
            ).props("flat no-caps dense").classes("hb-btn hb-btn-ghost w-full")
            self.offer_btn.set_visibility(self.room.mode != "demo")

    def _current_ai_level(self) -> str:
        for level in self.room.ai_levels.values():
            if level:
                return level
        return "medium"

    # ── синхронизация ──────────────────────────────────────────

    def sync(self) -> None:
        fresh = self.service.get_room(self.room_id)
        if fresh is None:
            return
        self.room = fresh
        state = fresh.state
        if state is None:
            return

        # чужой ход или таймаут — черновик больше не актуален
        if state.revision != self.seen_revision:
            self.seen_revision = state.revision
            self._reset(silent=True)

        self._paint(state)

    def _paint(self, state: GameState) -> None:
        b, r = state.score2.B, state.score2.R
        self.score_b.content = f'<span class="hb-score-val">{b / 2:.1f}</span>'
        self.score_r.content = f'<span class="hb-score-val">{r / 2:.1f}</span>'

        total = max(b + r, 1)
        self.bar.content = (
            f'<div class="hb-bar">'
            f'<span style="width:{b / total * 100:.1f}%;background:#E9EFF7"></span>'
            f'<span style="width:{r / total * 100:.1f}%;background:#FF5A5A"></span>'
            f"</div>"
        )

        turn_name = COLOR_NAME[state.turn]
        if state.result is not None:
            self.turn_line.content = '<div class="hb-turn hb-turn-done">Партия завершена</div>'
        elif self.is_my_turn():
            self.turn_line.content = (
                f'<div class="hb-turn hb-turn-mine">Ваш ход · {turn_name}</div>'
            )
        else:
            self.turn_line.content = f'<div class="hb-turn">Ход {turn_name.lower()}</div>'

        self._paint_timer(state)
        self.extra_line.content = (
            '<div class="hb-extra">Дополнительный ход за стену</div>'
            if state.extra_turn else ""
        )
        self._paint_players()
        self._paint_offer(state)
        self._paint_draft(state)
        self._paint_overlay(state)

    def _paint_timer(self, state: GameState) -> None:
        if state.deadline_ms is None:
            self.timer_line.content = '<div class="hb-timer hb-timer-off">без ограничения</div>'
            return
        left = max(0.0, (state.deadline_ms - time.time() * 1000) / 1000)
        warn = " hb-timer-low" if left <= 5 else ""
        self.timer_line.content = (
            f'<div class="hb-timer{warn}">{left:.0f}<span class="hb-timer-unit">с</span></div>'
        )

    def _paint_players(self) -> None:
        rows = []
        for color in ("B", "R"):
            player = self.room.colors.get(color)
            level = self.room.ai_levels.get(color)
            if player is not None:
                name = player.name
                tag = "вы" if player.id == get_actor_id() else ""
            elif level is not None:
                name = f"Компьютер · {level}"
                tag = ""
            else:
                name = "—"
                tag = ""
            dot = "#E9EFF7" if color == "B" else "#FF5A5A"
            rows.append(
                f'<div class="hb-player-row">'
                f'<span class="hb-score-dot" style="background:{dot}"></span>'
                f'<span class="hb-player-name">{name}</span>'
                f'<span class="hb-player-tag">{tag}</span>'
                f"</div>"
            )
        self.players_box.content = "".join(rows)

    def _paint_offer(self, state: GameState) -> None:
        offer = state.end_offer
        if offer is None:
            self.offer_banner.set_visibility(False)
            return
        self.offer_banner.set_visibility(True)
        i_can_answer = offer not in self.my_colors() or self.room.mode == "local"
        if self.room.mode == "local":
            self.offer_text.content = (
                f'<div class="hb-offer-text">{COLOR_NAME[offer]} предлагают завершить. '
                f"Соперник, подтвердите.</div>"
            )
            self.btn_accept.set_visibility(True)
        elif i_can_answer:
            self.offer_text.content = (
                '<div class="hb-offer-text">Соперник предлагает завершить партию</div>'
            )
            self.btn_accept.set_visibility(True)
        else:
            self.offer_text.content = (
                '<div class="hb-offer-text">Ждём ответа соперника…</div>'
            )
            self.btn_accept.set_visibility(False)

    def _paint_draft(self, state: GameState) -> None:
        hints: list[Point] = []
        if self.wall:
            last = self.wall[-1]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx, ny = last.x + dx, last.y + dy
                    if not (0 <= nx <= state.size and 0 <= ny <= state.size):
                        continue
                    node = Point(nx, ny)
                    if node in self.wall:
                        continue
                    if state.board[ny][nx] == state.turn or node == self.place:
                        hints.append(node)
            if len(self.wall) >= 3:
                hints.append(self.wall[0])
        elif self.place is not None:
            # стена начинается от новой точки: подсвечиваем соседние свои
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx, ny = self.place.x + dx, self.place.y + dy
                    if not (0 <= nx <= state.size and 0 <= ny <= state.size):
                        continue
                    if state.board[ny][nx] == state.turn:
                        hints.append(Point(nx, ny))

        self.board.set_source(self.view.render(
            state,
            draft_place=self.place,
            draft_wall=self.wall,
            interactive=state.turn if self.is_my_turn() else None,
            hint_nodes=hints,
        ))

        if not self.is_my_turn():
            self.draft_hint.content = '<span class="hb-draft-text hb-dim">Ждём хода соперника</span>'
            self.btn_submit.set_visibility(False)
            self.btn_reset.set_visibility(False)
            return

        self.btn_submit.set_visibility(True)
        self.btn_reset.set_visibility(True)
        if self.wall:
            need = max(0, 3 - len(self.wall))
            if need == 0:
                text = f"Стена: {len(self.wall)} точек. Замкните на первой точке."
            elif hints:
                text = f"Стена: {len(self.wall)} точек. Нужно ещё {need}."
            else:
                text = (f"Стена: {len(self.wall)} точек, продолжать нечем — "
                        "рядом нет ваших точек. Сбросьте или поставьте точку.")
        elif self.place is not None:
            text = ("Точка выбрана. Нажмите «Завершить ход»"
                    + (" или ведите стену от неё." if hints
                       else " — рядом нет ваших точек, стену вести не от чего."))
        else:
            text = "Кликните свободный узел или свою точку, чтобы начать стену."
        self.draft_hint.content = f'<span class="hb-draft-text">{text}</span>'

    def _paint_overlay(self, state: GameState) -> None:
        if state.result is None:
            self.overlay.set_visibility(False)
            self.finished_shown = False
            return
        if self.finished_shown:
            return
        self.finished_shown = True

        winner = state.result.winner
        if winner == "draw":
            title, accent = "Ничья", "#8A97A8"
        else:
            title = f"Победа: {COLOR_NAME[winner].lower()}"
            accent = "#E9EFF7" if winner == "B" else "#FF5A5A"

        reason = "по согласию" if state.result.reason == "agreement" else "ходов больше нет"
        b, r = state.result.score2.B / 2, state.result.score2.R / 2

        self.overlay.clear()
        with self.overlay:
            with ui.element("div").classes("hb-result"):
                ui.html(f'<div class="hb-result-kicker">{reason}</div>')
                ui.html(f'<div class="hb-result-title" style="color:{accent}">{title}</div>')
                ui.html(f'<div class="hb-result-score">{b:.1f} : {r:.1f}</div>')
                with ui.element("div").classes("flex gap-2 mt-4"):
                    ui.button("В лобби", on_click=lambda: ui.navigate.to("/")) \
                        .props("unelevated no-caps").classes("hb-btn") \
                        .style("background:#2FD46B;color:#04170B")
                    if self.room.mode == "network":
                        ui.button("Повтор", icon="movie",
                                  on_click=lambda: ui.navigate.to(f"/replay/{self.room_id}")) \
                            .props("flat no-caps").classes("hb-btn hb-btn-ghost")
        self.overlay.set_visibility(True)

    # ── клики по доске ─────────────────────────────────────────

    async def _on_click(self, e) -> None:
        state = self.room.state
        if state is None or state.result is not None:
            return
        if not self.is_my_turn():
            ui.notify("Сейчас не ваш ход", type="warning")
            return

        px = getattr(e, "image_x", None)
        py = getattr(e, "image_y", None)
        if px is None or py is None:
            return
        node = self.view.px_to_node(px, py)
        if node is None:
            return

        occupied = state.board[node.y][node.x]

        if occupied is None:
            submit = self._click_empty(state, node)
        elif occupied == state.turn:
            submit = self._click_own(state, node)
        else:
            ui.notify("Это точка соперника", type="warning")
            submit = False

        self._paint(state)
        if submit:
            await self._submit()

    def _click_empty(self, state: GameState, node: Point) -> bool:
        """Клик по свободному узлу. True — черновик готов, пора отправлять."""
        if self.wall:
            if node == self.wall[0] and len(self.wall) >= 3:
                return True
            ui.notify("Стену ведут по своим точкам", type="info")
            return False
        if self.place is None:
            self.place = node
            return False
        if self.place == node:
            return True
        # клик по другому свободному узлу — переносим точку, это ожидаемее
        self.place = node
        return False

    def _click_own(self, state: GameState, node: Point) -> bool:
        """Клик по своей точке: начало или продолжение стены."""
        if self.place is not None and not self.wall:
            if node == self.place:
                ui.notify("Это ваша новая точка — ведите стену от неё", type="info")
                return False
            if not _adjacent(self.place, node):
                ui.notify("Стена начинается с поставленной точки", type="warning")
                return False
            self.wall = [self.place, node]
            return False

        if not self.wall:
            self.wall = [node]
            return False

        if node == self.wall[0]:
            if len(self.wall) >= 3:
                return True
            ui.notify("Для стены нужно минимум 3 точки", type="warning")
            return False

        if node in self.wall:
            ui.notify("Эта точка уже в стене", type="info")
            return False

        if not _adjacent(self.wall[-1], node):
            ui.notify("Точки стены должны быть соседними", type="warning")
            return False

        self.wall.append(node)
        return False

    # ── действия ───────────────────────────────────────────────

    def _reset(self, silent: bool = False) -> None:
        self.place = None
        self.wall = []
        state = self.room.state
        if state is not None:
            self._paint(state)
        if not silent:
            ui.notify("Черновик сброшен", type="info")

    async def _submit(self) -> None:
        state = self.room.state
        if state is None:
            return
        if self.place is None and not self.wall:
            ui.notify("Сначала выберите ход", type="info")
            return
        if self.wall and len(self.wall) < 3:
            ui.notify("Для стены нужно минимум 3 точки", type="warning")
            return

        actor = self.actor_for(state.turn)
        if actor is None:
            ui.notify("За этот цвет ходит соперник", type="warning")
            return

        turn = Turn(
            place=self.place,
            wall=tuple(self.wall) if self.wall else None,
        )
        result = await self.service.submit_turn(
            self.room_id, actor, state.revision, turn,
        )
        if not result.ok:
            ui.notify(_error_text(result.error), type="negative")
            self.place = None
            self.wall = []
            self.sync()
            return
        self.place = None
        self.wall = []
        self.sync()

    async def _offer(self) -> None:
        """Предложить завершение. По заданию это вправе любой участник,
        независимо от того, чей сейчас ход."""
        state = self.room.state
        if state is None or state.result is not None:
            return

        # против компьютера подтверждать некому — сразу завершаем
        if self.room.mode == "vs_ai":
            await self._resign()
            return

        actor = self._my_actor()
        if actor is None:
            ui.notify("Вы не участник этой партии", type="warning")
            return
        result = await self.service.offer_end(self.room_id, actor, state.revision)
        if not result.ok:
            ui.notify(_error_text(result.error), type="warning")
        self.sync()

    def _my_actor(self) -> str | None:
        """actor_id этой вкладки в текущей комнате, любой из моих цветов."""
        for color in self.my_colors():
            actor = self.actor_for(color)
            if actor is not None:
                return actor
        return None

    async def _resign(self) -> None:
        """Сдаться в партии против компьютера: сервер завершает сразу."""
        state = self.room.state
        if state is None:
            return
        actor = self._my_actor()
        if actor is None:
            ui.notify("Вы не участник этой партии", type="warning")
            return
        result = await self.service.resign(self.room_id, actor, state.revision)
        if not result.ok:
            ui.notify(_error_text(result.error), type="warning")
        self.sync()

    async def _answer(self, accept: bool) -> None:
        state = self.room.state
        if state is None or state.end_offer is None:
            return
        # отвечает тот цвет, который НЕ предлагал
        other: Color = "R" if state.end_offer == "B" else "B"
        actor = self.actor_for(other)
        if actor is None:
            ui.notify("Ответить должен соперник", type="warning")
            return
        result = await self.service.answer_end(
            self.room_id, actor, state.revision, accept,
        )
        if not result.ok:
            ui.notify(_error_text(result.error), type="negative")
        self.sync()

    async def _change_level(self, e) -> None:
        for color, player in self.room.colors.items():
            if player is None:
                await self.service.set_ai_level(self.room_id, color, e.value)
                ui.notify(f"Сложность ИИ: {e.value}", type="info")

    # ── цикл ───────────────────────────────────────────────────

    async def tick(self) -> None:
        self.sync()
        state = self.room.state
        if state is None or state.result is not None:
            return

        if self.room.mode == "demo":
            if not self.ai_busy:
                self.ai_busy = True
                try:
                    await asyncio.sleep(self.demo_speed / 1000)
                    await self.service.play_ai_turn(self.room_id, state.turn)
                finally:
                    self.ai_busy = False
                    self.sync()
            return

        if self.room.mode == "vs_ai" and state.turn not in self.my_colors():
            if not self.ai_busy:
                self.ai_busy = True
                try:
                    await asyncio.sleep(0.35)
                    await self.service.play_ai_turn(self.room_id, state.turn)
                finally:
                    self.ai_busy = False
                    self.sync()


def _adjacent(a: Point, b: Point) -> bool:
    return max(abs(a.x - b.x), abs(a.y - b.y)) == 1


def _error_text(code: str | None) -> str:
    return {
        "wrongTurn": "Сейчас не ваш ход",
        "staleRevision": "Поле изменилось — обновите экран",
        "occupied": "Узел уже занят",
        "outOfBounds": "Точка вне поля",
        "invalidWall": "Стена не проходит проверку",
        "wallInsideOwn": "Стена заходит в свою территорию",
        "wallInsideEnemy": "Стена заходит на территорию соперника",
        "pendingOffer": "Сначала ответьте на предложение о завершении",
        "gameOver": "Партия уже завершена",
        "wrongActor": "Вы не участник этой партии",
        "internalError": "Ошибка правил на сервере",
    }.get(code or "", f"Ход отклонён: {code}")
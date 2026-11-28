"""Экран повтора: листание кадров сохранённой партии.

Кадры приходят из Store: кадр 0 — старт, дальше после каждого хода.
Правил здесь нет, только воспроизведение готовых снимков GameState.
"""

from __future__ import annotations

import asyncio

from nicegui import ui

from contracts.contracts import GameService, GameState
from ui.components.board import BoardView
from ui.components.shell import page
from ui.state import get_current_player

COLOR_NAME = {"B": "Чёрные", "R": "Красные"}


def render_replay_page(service: GameService, game_id: str) -> None:
    frames = service.replay(game_id)
    me = get_current_player()

    if not frames:
        with page(me, back_to="/"):
            with ui.element("div").classes("hb-main hb-center"):
                ui.html('<div class="hb-empty" style="max-width:420px">'
                        f"Запись партии <b>{game_id}</b> не найдена.<br>"
                        "Повтор сохраняется только для сетевых партий.</div>")
                ui.button("В лобби", on_click=lambda: ui.navigate.to("/")) \
                    .props("unelevated no-caps").classes("hb-btn") \
                    .style("background:#2FD46B;color:#04170B")
        return

    with page(me, back_to="/"):
        _Replay(frames, game_id)


class _Replay:
    def __init__(self, frames: list[GameState], game_id: str) -> None:
        self.frames = frames
        self.game_id = game_id
        self.idx = 0
        self.playing = False
        self.delay_ms = 700
        self.view = BoardView(frames[0].size)

        self._build()
        self._show()
        ui.timer(0.1, self.tick)

    # ── разметка ───────────────────────────────────────────────

    def _build(self) -> None:
        with ui.element("div").classes("hb-game"):
            with ui.element("div").classes("hb-game-board"):
                with ui.element("div").classes("hb-game-head"):
                    ui.html('<span class="hb-game-mode">Повтор партии</span>')
                    ui.html(f'<span class="hb-game-room">{self.game_id}</span>')
                self.board = ui.image("").classes("hb-board")
                self._controls()

            with ui.element("div").classes("hb-game-side"):
                self._info_panel()
                self._score_panel()
                self._timeline_panel()

    def _controls(self) -> None:
        with ui.element("div").classes("hb-replay-bar"):
            self.btn_first = ui.button(icon="first_page", on_click=lambda: self._goto(0)) \
                .props("flat round dense").style("color:#78859A")
            self.btn_prev = ui.button(icon="chevron_left", on_click=lambda: self._step(-1)) \
                .props("flat round dense").style("color:#C6D2E2")
            self.btn_play = ui.button(icon="play_arrow", on_click=self._toggle) \
                .props("unelevated round dense").style("background:#2FD46B;color:#04170B")
            self.btn_next = ui.button(icon="chevron_right", on_click=lambda: self._step(1)) \
                .props("flat round dense").style("color:#C6D2E2")
            self.btn_last = ui.button(icon="last_page", on_click=lambda: self._goto(len(self.frames) - 1)) \
                .props("flat round dense").style("color:#78859A")

            self.slider = ui.slider(min=0, max=len(self.frames) - 1, value=0, step=1,
                                    on_change=lambda e: self._goto(int(e.value))) \
                .props("label-always color=primary").classes("hb-replay-slider")

            ui.select({300: "0.3с", 700: "0.7с", 1200: "1.2с"}, value=700,
                      on_change=lambda e: setattr(self, "delay_ms", int(e.value))) \
                .props("dense borderless dark").style("width:82px")

    def _info_panel(self) -> None:
        with ui.element("div").classes("hb-panel-card"):
            ui.html('<div class="hb-panel-title">Кадр</div>')
            self.frame_line = ui.html("")
            self.turn_line = ui.html("")
            self.bar = ui.html("")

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

    def _timeline_panel(self) -> None:
        with ui.element("div").classes("hb-panel-card"):
            ui.html('<div class="hb-panel-title">Ходы</div>')
            self.timeline = ui.html("").classes("hb-timeline")

    # ── отрисовка ──────────────────────────────────────────────

    def _show(self) -> None:
        state = self.frames[self.idx]
        self.board.set_source(self.view.render(state))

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

        self.frame_line.content = (
            f'<div class="hb-turn">{self.idx + 1}'
            f'<span class="hb-dim" style="font-size:13px"> / {len(self.frames)}</span></div>'
        )

        if state.result is not None:
            winner = state.result.winner
            text = "ничья" if winner == "draw" else f"победа: {COLOR_NAME[winner].lower()}"
            self.turn_line.content = f'<div class="hb-timer-off">финал · {text}</div>'
        else:
            self.turn_line.content = (
                f'<div class="hb-timer-off">ход {state.turn_number} · '
                f"{COLOR_NAME[state.turn].lower()}</div>"
            )

        self.slider.value = self.idx
        self._paint_timeline()

    def _paint_timeline(self) -> None:
        cells = []
        for i, frame in enumerate(self.frames):
            if i == self.idx:
                cls = "hb-tick hb-tick-now"
            elif frame.result is not None:
                cls = "hb-tick hb-tick-end"
            else:
                cls = "hb-tick"
            cells.append(f'<span class="{cls}" data-i="{i}"></span>')
        self.timeline.content = f'<div class="hb-ticks">{"".join(cells)}</div>'

    # ── управление ─────────────────────────────────────────────

    def _goto(self, idx: int) -> None:
        self.idx = max(0, min(len(self.frames) - 1, idx))
        self._show()

    def _step(self, delta: int) -> None:
        self.playing = False
        self.btn_play.props("icon=play_arrow")
        self._goto(self.idx + delta)

    def _toggle(self) -> None:
        self.playing = not self.playing
        self.btn_play.props(f"icon={'pause' if self.playing else 'play_arrow'}")
        if self.playing and self.idx >= len(self.frames) - 1:
            self._goto(0)

    async def tick(self) -> None:
        if not self.playing:
            return
        await asyncio.sleep(self.delay_ms / 1000)
        if not self.playing:
            return
        if self.idx < len(self.frames) - 1:
            self._goto(self.idx + 1)
        else:
            self.playing = False
            self.btn_play.props("icon=play_arrow")
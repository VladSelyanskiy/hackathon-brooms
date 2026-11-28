from __future__ import annotations

import asyncio
from nicegui import ui

from contracts.contracts import GameService, GameState
from ui.components.board import BoardView


def render_replay_page(service: GameService, game_id: str):
    frames = service.replay(game_id)

    if not frames:
        with ui.column().classes("w-full items-center justify-center p-12"):
            ui.icon("movie_off", size="xl").classes("text-slate-400 mb-2")
            ui.label(f"Запись матча #{game_id} не найдена").classes("text-2xl font-bold")
            ui.button("Вернуться в лобби", on_click=lambda: ui.navigate.to("/")).classes("mt-4")
        return

    class ReplayState:
        def __init__(self):
            self.frame_idx = 0
            self.is_playing = False
            self.delay_ms = 800
            self.board_view = BoardView(frames[0].size)

    rs = ReplayState()

    with ui.column().classes("w-full max-w-5xl mx-auto p-6 items-center gap-4"):
        # Верхняя панель
        with ui.row().classes("w-full items-center justify-between border-b pb-3"):
            with ui.row().classes("items-center gap-3"):
                ui.button(icon="arrow_back", on_click=lambda: ui.navigate.to("/")).props(
                    "flat round dense"
                )
                ui.label(f"Визуализация матча #{game_id} (Часть 5.5)").classes(
                    "text-xl font-bold text-slate-800"
                )

            with ui.row().classes("gap-3 items-center"):
                frame_badge = ui.badge("Кадр 1 из 1", color="primary").classes(
                    "text-sm font-mono px-3 py-1"
                )
                score_badge = ui.badge("0.0 : 0.0", color="slate-8").classes(
                    "text-sm font-mono px-3 py-1"
                )

        # Доска
        board_img = ui.interactive_image(cross=False).classes(
            "shadow-xl border border-slate-300 rounded-lg bg-white"
        )

        # Панель управления воспроизведением (Часть 5.5)
        with ui.card().classes("w-full p-4 shadow-sm border border-slate-200 gap-3"):
            # Слайдер кадров
            frame_slider = ui.slider(
                min=0, max=len(frames) - 1, value=0, step=1, on_change=lambda e: go_to_frame(int(e.value))
            ).props("label-always color=primary")

            # Кнопки перемещения
            with ui.row().classes("w-full justify-center items-center gap-3"):
                ui.button(icon="first_page", on_click=lambda: go_to_frame(0)).props("flat")
                ui.button(icon="chevron_left", on_click=lambda: step_frame(-1)).props("outline")
                play_btn = ui.button(icon="play_arrow", color="primary", on_click=lambda: toggle_play()).props("unelevated")
                ui.button(icon="chevron_right", on_click=lambda: step_frame(1)).props("outline")
                ui.button(icon="last_page", on_click=lambda: go_to_frame(len(frames) - 1)).props("flat")

            with ui.row().classes("w-full justify-between items-center text-xs text-slate-500 pt-2 border-t"):
                turn_info = ui.label("Ход: 1, Чёрные")
                with ui.row().classes("items-center gap-2"):
                    ui.label("Скорость (мс):")
                    ui.select(
                        options={300: "0.3 с", 600: "0.6 с", 1000: "1.0 с", 1500: "1.5 с"},
                        value=800,
                        on_change=lambda e: setattr(rs, "delay_ms", int(e.value)),
                    ).props("dense outlined")

    def update_view():
        idx = rs.frame_idx
        state: GameState = frames[idx]
        svg_b64 = rs.board_view.render_svg(state=state)
        board_img.set_source(svg_b64)

        frame_badge.text = f"Кадр {idx + 1} из {len(frames)}"
        score_badge.text = f"Черные: {state.score2.B / 2:.1f}  |  Красные: {state.score2.R / 2:.1f}"
        turn_info.text = f"Ход: {state.turn_number}, {('Черные' if state.turn == 'B' else 'Красные')}"
        frame_slider.value = idx

    def go_to_frame(idx: int):
        rs.frame_idx = max(0, min(len(frames) - 1, idx))
        update_view()

    def step_frame(delta: int):
        go_to_frame(rs.frame_idx + delta)

    def toggle_play():
        rs.is_playing = not rs.is_playing
        play_btn.props(f"icon={'pause' if rs.is_playing else 'play_arrow'}")

    async def play_loop():
        while True:
            await asyncio.sleep(rs.delay_ms / 1000.0)
            if rs.is_playing:
                if rs.frame_idx < len(frames) - 1:
                    step_frame(1)
                else:
                    rs.is_playing = False
                    play_btn.props("icon=play_arrow")

    update_view()
    asyncio.create_task(play_loop())

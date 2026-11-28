from __future__ import annotations

import asyncio
import time
from typing import List, Optional
from nicegui import ui

from contracts.contracts import (
    Color,
    GameResult,
    GameService,
    GameState,
    Level,
    Point,
    Room,
    Turn,
)
from ui.components.board import BoardView, are_8_neighbors
from ui.state import get_current_player


def render_game_page(service: GameService, room_id: str):
    player = get_current_player()
    room = service.get_room(room_id)

    if room is None:
        with ui.column().classes("w-full items-center justify-center p-12"):
            ui.icon("error_outline", size="xl").classes("text-red-500 mb-2")
            ui.label(f"Комната {room_id} не найдена").classes("text-2xl font-bold")
            ui.button("В лобби", on_click=lambda: ui.navigate.to("/")).classes("mt-4")
        return

    # Локальное состояние для черновика хода
    class PageState:
        def __init__(self):
            self.room: Room = room
            self.draft_place: Optional[Point] = None
            self.draft_wall: List[Point] = []
            self.last_seen_revision: int = -1
            self.board_view = BoardView(room.settings.size)
            self.demo_paused = False
            self.demo_speed_ms = 600

    ps = PageState()

    def get_effective_actor_id(color: Color) -> str:
        """Определить actor_id для хода этим цветом."""
        if ps.room.mode == "local":
            # В локальном режиме текущий игрок за компом управляет обоими цветами
            p = ps.room.colors.get(color)
            return p.id if p else player.id
        elif ps.room.mode == "network":
            return player.id
        elif ps.room.mode == "vs_ai":
            # Человек может ходить только за свой цвет
            p = ps.room.colors.get(color)
            return p.id if p else player.id
        else:
            return player.id

    def is_my_turn() -> bool:
        state = ps.room.state
        if state is None or state.result is not None:
            return False
        if ps.room.mode == "local":
            return True
        if ps.room.mode == "demo":
            return False
        # Для network и vs_ai
        expected_player = ps.room.colors.get(state.turn)
        return expected_player is not None and expected_player.id == player.id

    # --- UI Компоненты ---
    with ui.column().classes("w-full max-w-7xl mx-auto p-4 gap-4"):
        # Верхняя панель
        with ui.row().classes("w-full items-center justify-between border-b pb-3"):
            with ui.row().classes("items-center gap-3"):
                ui.button(icon="arrow_back", on_click=lambda: ui.navigate.to("/")).props(
                    "flat round dense"
                )
                mode_names = {
                    "local": "Два игрока за одним ПК (Часть 2)",
                    "network": f"Сетевая игра #{room_id} (Часть 3)",
                    "vs_ai": "Игра против Компьютера (Часть 4)",
                    "demo": "Деморежим (Часть 5.6)",
                }
                ui.label(mode_names.get(ps.room.mode, ps.room.mode)).classes(
                    "text-xl font-bold text-slate-800"
                )

            with ui.row().classes("gap-3 items-center"):
                black_score_badge = ui.badge("Черные: 0.0", color="grey-9").classes(
                    "text-base px-3 py-1 font-mono"
                )
                red_score_badge = ui.badge("Красные: 0.0", color="red-7").classes(
                    "text-base px-3 py-1 font-mono"
                )

        # Ожидание второго игрока в сетевой игре
        waiting_container = ui.column().classes("w-full items-center p-12")
        waiting_container.set_visibility(ps.room.state is None)
        with waiting_container:
            ui.spinner(size="lg", color="primary")
            ui.label("Ожидание подключения второго игрока...").classes(
                "text-2xl font-bold mt-4"
            )
            ui.label(
                f"Сообщите сопернику номер комнаты: {room_id} или откройте эту страницу со второго устройства"
            ).classes("text-slate-500 mt-2")

        # Основной игровой блок
        game_container = ui.row().classes("w-full justify-center gap-8")
        game_container.set_visibility(ps.room.state is not None)

        with game_container:
            # Левая колонка: Индикатор хода, доска, кнопки
            with ui.column().classes("items-center"):
                with ui.row().classes("items-center justify-between w-full mb-2 px-2"):
                    turn_indicator = ui.label("Ход: Черные").classes("text-2xl font-bold")
                    extra_turn_badge = ui.badge(
                        "★ Дополнительный ход", color="amber-8"
                    ).classes("text-sm animate-bounce")
                    extra_turn_badge.set_visibility(False)

                # Предложение о завершении
                offer_banner = ui.card().classes(
                    "w-full bg-amber-50 border border-amber-300 p-3 mb-2 items-center justify-between"
                )
                offer_banner.set_visibility(False)
                with offer_banner:
                    offer_text = ui.label("Соперник предлагает завершить игру").classes(
                        "font-semibold text-amber-900"
                    )
                    with ui.row().classes("gap-2"):
                        ui.button(
                            "Принять",
                            color="positive",
                            on_click=lambda: answer_offer(True),
                        ).props("dense unelevated")
                        ui.button(
                            "Отклонить",
                            color="negative",
                            on_click=lambda: answer_offer(False),
                        ).props("dense outline")

                # Доска
                board_img = ui.interactive_image(
                    cross=False,
                    on_mouse=lambda e: on_board_click(e),
                    events=["click"],
                ).classes("shadow-xl border border-slate-300 rounded-lg cursor-pointer bg-white")

                # Кнопки черновика
                with ui.row().classes("mt-4 gap-3"):
                    btn_submit = ui.button(
                        "Завершить ход",
                        icon="check",
                        color="primary",
                        on_click=lambda: submit_draft(),
                    ).props("unelevated")
                    btn_reset = ui.button(
                        "Сбросить черновик",
                        icon="undo",
                        color="warning",
                        on_click=lambda: reset_draft(),
                    ).props("outline")

            # Правая колонка: Таймер, Управление, Инфо
            with ui.column().classes("w-88 gap-4"):
                with ui.card().classes("w-full p-5 shadow-sm border border-slate-200"):
                    timer_label = ui.label("Таймер: --").classes(
                        "text-2xl font-mono font-bold text-amber-600 mb-2"
                    )

                    # Управление ИИ (Часть 4)
                    ai_card = ui.column().classes("w-full border-t pt-2")
                    ai_card.set_visibility(ps.room.mode == "vs_ai")
                    with ai_card:
                        ui.label("Сложность ИИ (на лету):").classes(
                            "text-xs font-semibold text-slate-500 uppercase"
                        )
                        ai_level_select = ui.select(
                            options={
                                "easy": "🟢 Простой (Easy)",
                                "medium": "🟡 Средний (Medium)",
                                "hard": "🔴 Максимальный (Hard)",
                            },
                            value="medium",
                            on_change=lambda e: change_ai_level(e.value),
                        ).classes("w-full")

                    # Управление Деморежимом (Часть 5.6)
                    demo_card = ui.column().classes("w-full border-t pt-2")
                    demo_card.set_visibility(ps.room.mode == "demo")
                    with demo_card:
                        ui.label("Скорость демонстрации (мс):").classes(
                            "text-xs font-semibold text-slate-500 uppercase"
                        )
                        ui.slider(
                            min=100,
                            max=2000,
                            step=100,
                            value=600,
                            on_change=lambda e: setattr(ps, "demo_speed_ms", int(e.value)),
                        ).props("label-always color=primary")
                        demo_btn = ui.button(
                            "Пауза", on_click=lambda: toggle_demo_pause()
                        ).props("outline w-full mt-2")

                    # Досрочное завершение (Часть 2.6 / 3.3)
                    ui.button(
                        "Предложить ничью / сдаться",
                        icon="handshake",
                        color="negative",
                        on_click=lambda: request_offer_end(),
                    ).props("outline w-full mt-4")

                # Карточка информации
                with ui.card().classes("w-full p-4 shadow-sm border border-slate-200"):
                    ui.label("Параметры матча").classes(
                        "text-sm font-bold text-slate-700 mb-1"
                    )
                    ui.label(f"Размер поля: {ps.room.settings.size}×{ps.room.settings.size}").classes(
                        "text-xs text-slate-600"
                    )
                    ui.label(f"Кладов на поле: {len(ps.room.gems)}").classes(
                        "text-xs text-slate-600"
                    )
                    ui.label(
                        f"Лимит хода: {ps.room.settings.turn_limit_ms // 1000 if ps.room.settings.turn_limit_ms else 'Без лимита'} сек"
                    ).classes("text-xs text-slate-600")

    # --- Функции взаимодействия ---

    def reset_draft():
        ps.draft_place = None
        ps.draft_wall.clear()
        update_board()

    async def submit_draft():
        state = ps.room.state
        if state is None:
            return

        actor_id = get_effective_actor_id(state.turn)

        turn = None
        if ps.draft_place and not ps.draft_wall:
            turn = Turn(place=ps.draft_place)
        elif ps.draft_wall:
            # Стена должна быть замкнута
            if len(ps.draft_wall) >= 3:
                turn = Turn(place=ps.draft_place, wall=tuple(ps.draft_wall))
            else:
                ui.notify("Стена должна содержать не менее 3 точек!", type="warning")
                return
        else:
            ui.notify("Сначала выберите ход на поле!", type="info")
            return

        result = await service.submit_turn(
            room_id=ps.room.id,
            actor_id=actor_id,
            expected_revision=state.revision,
            turn=turn,
        )

        if not result.ok:
            ui.notify(f"Ошибка хода: {result.error}", type="negative")
        else:
            reset_draft()
            sync_room()

    def on_board_click(e):
        state = ps.room.state
        if state is None or state.result is not None:
            return
        if not is_my_turn():
            ui.notify("Сейчас не ваш ход!", type="warning")
            return

        image_x = getattr(e, "image_x", None)
        image_y = getattr(e, "image_y", None)
        if image_x is None or image_y is None:
            return

        pt = ps.board_view.px_to_grid(image_x, image_y)
        if pt is None:
            return

        color = state.turn
        existing_color = (
            state.board[pt.y][pt.x]
            if (0 <= pt.y < len(state.board) and 0 <= pt.x < len(state.board[pt.y]))
            else None
        )

        # 1. Если кликнули на свободный узел
        if existing_color is None:
            if not ps.draft_place and not ps.draft_wall:
                ps.draft_place = pt
                update_board()
            elif ps.draft_place == pt:
                # Кликнули второй раз на ту же точку — подтверждаем ход!
                submit_draft()
            else:
                ui.notify("Точка хода уже выбрана или чертится стена!", type="info")

        # 2. Если кликнули на точку своего цвета
        elif existing_color == color:
            # Начинаем строить стену от старой точки или продолжаем
            if not ps.draft_wall:
                # Начинаем стену от этой точки
                ps.draft_wall.append(pt)
                update_board()
            else:
                # Замыкание контура?
                if pt == ps.draft_wall[0] and len(ps.draft_wall) >= 3:
                    # Замыкаем! Отправляем ход
                    submit_draft()
                elif are_8_neighbors(ps.draft_wall[-1], pt) and pt not in ps.draft_wall:
                    ps.draft_wall.append(pt)
                    update_board()
                else:
                    ui.notify("Точка должна быть соседней к предыдущей!", type="warning")

    def update_board():
        state = ps.room.state
        if state is None:
            return
        interactive_col = state.turn if is_my_turn() else None
        svg_b64 = ps.board_view.render_svg(
            state=state,
            draft_place=ps.draft_place,
            draft_wall=ps.draft_wall,
            interactive_color=interactive_col,
        )
        board_img.set_source(svg_b64)

    async def change_ai_level(lvl: str):
        # Находим цвет ИИ
        state = ps.room.state
        if state:
            for c, p in ps.room.colors.items():
                if p is None:  # за этот цвет играет ИИ
                    await service.set_ai_level(ps.room.id, c, lvl)  # type: ignore[arg-type]
                    ui.notify(f"Сложность ИИ изменена на {lvl}")

    def toggle_demo_pause():
        ps.demo_paused = not ps.demo_paused
        demo_btn.text = "Продолжить" if ps.demo_paused else "Пауза"

    async def request_offer_end():
        state = ps.room.state
        if state is None:
            return
        actor_id = get_effective_actor_id(state.turn)
        res = await service.offer_end(ps.room.id, actor_id, state.revision)
        if not res.ok:
            ui.notify(f"Не удалось отправить предложение: {res.error}", type="warning")
        else:
            ui.notify("Предложение о завершении отправлено", type="info")
            sync_room()

    async def answer_offer(accept: bool):
        state = ps.room.state
        if state is None:
            return
        actor_id = get_effective_actor_id(state.turn)
        res = await service.answer_end(ps.room.id, actor_id, state.revision, accept)
        if not res.ok:
            ui.notify(f"Ошибка ответа: {res.error}", type="negative")
        else:
            sync_room()

    def sync_room():
        updated = service.get_room(room_id)
        if updated is None:
            return
        ps.room = updated
        state = ps.room.state

        if state is None:
            waiting_container.set_visibility(True)
            game_container.set_visibility(False)
            return

        waiting_container.set_visibility(False)
        game_container.set_visibility(True)

        # Счёт
        black_score_badge.text = f"Черные: {state.score2.B / 2:.1f}"
        red_score_badge.text = f"Красные: {state.score2.R / 2:.1f}"

        # Ход
        is_b = state.turn == "B"
        turn_indicator.text = f"Ход: {'Черные' if is_b else 'Красные'}"
        turn_indicator.style(f"color: {'#0f172a' if is_b else '#dc2626'}")
        extra_turn_badge.set_visibility(state.extra_turn)

        # Баннер предложения завершить
        if state.end_offer is not None:
            offer_banner.set_visibility(True)
            if state.end_offer == state.turn and not is_my_turn():
                offer_text.text = "Соперник предлагает завершить игру досрочно"
            else:
                offer_text.text = "Ожидание ответа соперника..."
        else:
            offer_banner.set_visibility(False)

        # Если ревизия изменилась, сбрасываем черновик
        if state.revision != ps.last_seen_revision:
            ps.last_seen_revision = state.revision
            ps.draft_place = None
            ps.draft_wall.clear()
            update_board()

        # Результат игры
        if state.result is not None:
            winner = state.result.winner
            winner_text = "Ничья!" if winner == "draw" else f"Победили {'Черные' if winner == 'B' else 'Красные'}!"
            turn_indicator.text = f"Игра окончена: {winner_text}"
            turn_indicator.style("color: #16a34a")

    # Периодический опрос таймера и синхронизации
    now_ts = int(time.time() * 1000)

    async def game_loop():
        while True:
            await asyncio.sleep(0.2)
            cur_ms = int(time.time() * 1000)
            await service.expire_if_needed(room_id, cur_ms)
            sync_room()

            state = ps.room.state
            if state and state.result is None:
                # Обновление таймера на экране
                if state.deadline_ms is not None:
                    rem_sec = max(0, (state.deadline_ms - cur_ms) / 1000.0)
                    timer_label.text = f"Таймер хода: {rem_sec:.1f} с"
                else:
                    timer_label.text = "Таймер: без лимита"

                # Автоход ИИ в режиме vs_ai
                if ps.room.mode == "vs_ai" and ps.room.colors.get(state.turn) is None:
                    await asyncio.sleep(0.3)
                    await service.play_ai_turn(room_id, state.turn)
                    sync_room()

                # Автоход в деморежиме
                elif ps.room.mode == "demo" and not ps.demo_paused:
                    await asyncio.sleep(ps.demo_speed_ms / 1000.0)
                    await service.play_ai_turn(room_id, state.turn)
                    sync_room()

    ui.timer(0.2, sync_room, once=True)
    asyncio.create_task(game_loop())

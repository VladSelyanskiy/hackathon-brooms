from __future__ import annotations

import time
from nicegui import ui

from contracts.contracts import (
    Color,
    GameService,
    GameSettings,
    Level,
    Player,
)
from ui.state import get_current_player, set_player_name


def render_lobby_page(service: GameService):
    player = get_current_player()

    with ui.column().classes("w-full max-w-6xl mx-auto p-6 gap-6"):
        # Верхняя плашка профиля
        with ui.card().classes(
            "w-full p-4 bg-gradient-to-r from-slate-900 to-slate-800 text-white shadow-md flex-row justify-between items-center"
        ):
            with ui.row().classes("items-center gap-3"):
                ui.icon("sports_esports", size="lg").classes("text-amber-400")
                with ui.column().classes("gap-0"):
                    ui.label("Региональный Хакатон: Игра «Точки»").classes(
                        "text-xl font-bold tracking-tight"
                    )
                    ui.label("ВоГУ & Сбер, Вологда 2026").classes(
                        "text-xs text-slate-300"
                    )

            with ui.row().classes("items-center gap-3"):
                ui.label("Ваше имя:").classes("text-sm text-slate-300")
                name_input = (
                    ui.input(value=player.name)
                    .props("dense dark outlined")
                    .classes("w-44 text-white")
                )

                def on_name_change():
                    nonlocal player
                    player = set_player_name(name_input.value)
                    ui.notify(f"Имя сохранено: {player.name}", type="positive")

                name_input.on("change", on_name_change)

        # Вкладки основных разделов
        with ui.tabs().classes("w-full border-b") as tabs:
            tab_play = ui.tab("play", label="Режимы игры", icon="play_arrow")
            tab_network = ui.tab("network", label="Сетевые комнаты (Часть 3)", icon="wifi")
            tab_history = ui.tab("history", label="История матчей (Часть 5.3)", icon="history")
            tab_ranking = ui.tab("ranking", label="Рейтинг (Часть 5.4)", icon="leaderboard")

        with ui.tab_panels(tabs, value="play").classes("w-full bg-transparent"):
            # ─────────────────────────────────────────────────────────────
            # 1. ВКЛАДКА РЕЖИМОВ
            # ─────────────────────────────────────────────────────────────
            with ui.tab_panel("play").classes("p-0 pt-4"):
                with ui.row().classes("w-full gap-6 justify-center"):
                    # Карточка 1: Локальная игра (Часть 2)
                    with ui.card().classes(
                        "w-88 p-5 shadow-sm border border-slate-200 flex flex-col justify-between hover:shadow-md transition"
                    ):
                        with ui.column().classes("w-full gap-3"):
                            with ui.row().classes("items-center gap-2"):
                                ui.icon("group", size="md").classes("text-blue-600")
                                ui.label("Два игрока за одним ПК").classes(
                                    "text-lg font-bold text-slate-800"
                                )
                            ui.label(
                                "Классический режим Hotseat: по очереди ставите точки за одним экраном."
                            ).classes("text-xs text-slate-500")

                            ui.separator()
                            ui.label("Размер поля N:").classes("text-xs font-semibold text-slate-600")
                            local_size_slider = ui.slider(
                                min=4, max=20, value=8, step=1
                            ).props("label-always color=primary")

                            ui.label("Клады (Часть 5.2):").classes(
                                "text-xs font-semibold text-slate-600"
                            )
                            local_gems_select = ui.select(
                                options={0: "Без кладов", 3: "3 клада", 6: "6 кладов"},
                                value=0,
                            ).classes("w-full")

                            ui.label("Таймер на ход (Часть 5.1):").classes(
                                "text-xs font-semibold text-slate-600"
                            )
                            local_timer_select = ui.select(
                                options={
                                    None: "Без ограничения",
                                    15000: "15 секунд",
                                    30000: "30 секунд",
                                    60000: "60 секунд",
                                },
                                value=30000,
                            ).classes("w-full")

                        async def start_local_game():
                            p2 = Player(id="local_guest", name="Игрок 2")
                            settings = GameSettings(
                                size=int(local_size_slider.value),
                                gems_count=int(local_gems_select.value),
                                turn_limit_ms=local_timer_select.value,
                            )
                            room = await service.start_local(player, p2, settings)
                            ui.navigate.to(f"/game/{room.id}")

                        ui.button(
                            "Начать партию (Часть 2)",
                            icon="play_circle",
                            color="primary",
                            on_click=start_local_game,
                        ).props("unelevated w-full mt-4")

                    # Карточка 2: Против Компьютера (Часть 4)
                    with ui.card().classes(
                        "w-88 p-5 shadow-sm border border-slate-200 flex flex-col justify-between hover:shadow-md transition"
                    ):
                        with ui.column().classes("w-full gap-3"):
                            with ui.row().classes("items-center gap-2"):
                                ui.icon("smart_toy", size="md").classes("text-amber-600")
                                ui.label("Игра против Компьютера").classes(
                                    "text-lg font-bold text-slate-800"
                                )
                            ui.label(
                                "Сразитесь с ИИ одной из трех сложностей (можно менять на лету)."
                            ).classes("text-xs text-slate-500")

                            ui.separator()
                            ui.label("Сложность ИИ:").classes(
                                "text-xs font-semibold text-slate-600"
                            )
                            ai_level_select = ui.select(
                                options={
                                    "easy": "🟢 Простой (Easy)",
                                    "medium": "🟡 Средний (Medium)",
                                    "hard": "🔴 Максимальный (Hard)",
                                },
                                value="medium",
                            ).classes("w-full")

                            ui.label("Ваш цвет:").classes(
                                "text-xs font-semibold text-slate-600"
                            )
                            ai_color_select = ui.select(
                                options={"B": "Черные (первый ход)", "R": "Красные (второй ход)"},
                                value="B",
                            ).classes("w-full")

                            ui.label("Размер поля N:").classes("text-xs font-semibold text-slate-600")
                            ai_size_slider = ui.slider(
                                min=4, max=20, value=8, step=1
                            ).props("label-always color=amber")

                        async def start_vs_ai_game():
                            settings = GameSettings(
                                size=int(ai_size_slider.value),
                                gems_count=0,
                                turn_limit_ms=None,
                            )
                            room = await service.start_vs_ai(
                                human=player,
                                human_color=ai_color_select.value,  # type: ignore[arg-type]
                                level=ai_level_select.value,  # type: ignore[arg-type]
                                settings=settings,
                            )
                            ui.navigate.to(f"/game/{room.id}")

                        ui.button(
                            "Играть с ИИ (Часть 4)",
                            icon="play_circle",
                            color="amber-8",
                            on_click=start_vs_ai_game,
                        ).props("unelevated w-full mt-4")

                    # Карточка 3: Деморежим (Часть 5.6)
                    with ui.card().classes(
                        "w-88 p-5 shadow-sm border border-slate-200 flex flex-col justify-between hover:shadow-md transition"
                    ):
                        with ui.column().classes("w-full gap-3"):
                            with ui.row().classes("items-center gap-2"):
                                ui.icon("visibility", size="md").classes("text-purple-600")
                                ui.label("Деморежим: ИИ vs ИИ").classes(
                                    "text-lg font-bold text-slate-800"
                                )
                            ui.label(
                                "Автоматическая игра компьютера сам с собой для демонстрации жюри."
                            ).classes("text-xs text-slate-500")

                            ui.separator()
                            ui.label("Стратегия за Чёрных:").classes(
                                "text-xs font-semibold text-slate-600"
                            )
                            demo_b_select = ui.select(
                                options={"easy": "Easy", "medium": "Medium", "hard": "Hard"},
                                value="easy",
                            ).classes("w-full")

                            ui.label("Стратегия за Красных:").classes(
                                "text-xs font-semibold text-slate-600"
                            )
                            demo_r_select = ui.select(
                                options={"easy": "Easy", "medium": "Medium", "hard": "Hard"},
                                value="hard",
                            ).classes("w-full")

                            ui.label("Размер поля:").classes("text-xs font-semibold text-slate-600")
                            demo_size_slider = ui.slider(
                                min=4, max=12, value=6, step=1
                            ).props("label-always color=purple")

                        async def start_demo_game():
                            settings = GameSettings(
                                size=int(demo_size_slider.value),
                                gems_count=0,
                                turn_limit_ms=None,
                            )
                            room = await service.start_demo(
                                black_level=demo_b_select.value,  # type: ignore[arg-type]
                                red_level=demo_r_select.value,  # type: ignore[arg-type]
                                settings=settings,
                            )
                            ui.navigate.to(f"/game/{room.id}")

                        ui.button(
                            "Запустить демо (Часть 5.6)",
                            icon="smart_display",
                            color="purple-7",
                            on_click=start_demo_game,
                        ).props("unelevated w-full mt-4")

            # ─────────────────────────────────────────────────────────────
            # 2. ВКЛАДКА СЕТЕВЫХ ИГР (Часть 3)
            # ─────────────────────────────────────────────────────────────
            with ui.tab_panel("network").classes("p-0 pt-4"):
                with ui.row().classes("w-full justify-between items-center mb-4"):
                    ui.label("Открытые сетевые комнаты").classes("text-xl font-bold")
                    with ui.row().classes("gap-2"):
                        ui.button(
                            "Обновить",
                            icon="refresh",
                            on_click=lambda: refresh_rooms(),
                        ).props("outline dense")
                        ui.button(
                            "Создать комнату",
                            icon="add",
                            color="primary",
                            on_click=lambda: create_dialog.open(),
                        ).props("unelevated dense")

                rooms_container = ui.column().classes("w-full gap-2")

                def refresh_rooms():
                    rooms_container.clear()
                    active_rooms = service.list_rooms()
                    if not active_rooms:
                        with rooms_container:
                            ui.label("Сейчас нет комнат, ожидающих подключения. Создайте новую!").classes(
                                "text-slate-500 italic py-8 text-center w-full"
                            )
                        return

                    for r in active_rooms:
                        with rooms_container:
                            with ui.card().classes(
                                "w-full p-3 flex-row justify-between items-center border shadow-xs"
                            ):
                                with ui.row().classes("items-center gap-3"):
                                    ui.icon("wifi", color="primary")
                                    with ui.column().classes("gap-0"):
                                        ui.label(f"Комната: {r.id} (Создатель: {r.host_name})").classes(
                                            "font-semibold text-slate-800"
                                        )
                                        ui.label(
                                            f"Поле {r.size}×{r.size} • Таймер: {r.turn_limit_ms // 1000 if r.turn_limit_ms else 'Без лимита'} с"
                                        ).classes("text-xs text-slate-500")

                                ui.button(
                                    "Присоединиться",
                                    color="positive",
                                    on_click=lambda rid=r.id: join_net_game(rid),
                                ).props("dense unelevated")

                async def join_net_game(rid: str):
                    joined = await service.join_room(rid, player)
                    if joined is None:
                        ui.notify("Не удалось войти (комната занята или закрыта)", type="warning")
                    else:
                        ui.navigate.to(f"/game/{rid}")

                # Диалог создания комнаты
                with ui.dialog() as create_dialog, ui.card().classes("w-96 p-5 gap-3"):
                    ui.label("Параметры новой комнаты").classes("text-lg font-bold")
                    ui.label("Размер поля N:").classes("text-xs font-semibold text-slate-600")
                    net_size = ui.slider(min=4, max=20, value=10, step=1).props("label-always")
                    ui.label("Кладов на поле:").classes("text-xs font-semibold text-slate-600")
                    net_gems = ui.select({0: "0", 3: "3", 5: "5"}, value=0).classes("w-full")
                    ui.label("Таймер хода (сек):").classes("text-xs font-semibold text-slate-600")
                    net_timer = ui.select(
                        {None: "Без таймера", 15000: "15 с", 30000: "30 с", 60000: "60 с"},
                        value=30000,
                    ).classes("w-full")

                    async def do_create():
                        settings = GameSettings(
                            size=int(net_size.value),
                            gems_count=int(net_gems.value),
                            turn_limit_ms=net_timer.value,
                        )
                        r = await service.create_room(player, settings)
                        create_dialog.close()
                        ui.navigate.to(f"/game/{r.id}")

                    with ui.row().classes("w-full justify-end gap-2 mt-4"):
                        ui.button("Отмена", on_click=create_dialog.close).props("flat")
                        ui.button("Создать", color="primary", on_click=do_create).props("unelevated")

                refresh_rooms()

            # ─────────────────────────────────────────────────────────────
            # 3. ВКЛАДКА ИСТОРИИ (Часть 5.3)
            # ─────────────────────────────────────────────────────────────
            with ui.tab_panel("history").classes("p-0 pt-4"):
                ui.label("История завершенных сетевых партий").classes("text-xl font-bold mb-4")
                history_list = service.history()
                if not history_list:
                    ui.label("История пока пуста. Сыграйте сетевой матч!").classes(
                        "text-slate-500 italic py-8 text-center w-full"
                    )
                else:
                    columns = [
                        {"name": "id", "label": "Матч", "field": "game_id", "align": "left"},
                        {"name": "players", "label": "Игроки (Ч vs К)", "field": "players_text", "align": "left"},
                        {"name": "winner", "label": "Победитель", "field": "winner_text", "align": "center"},
                        {"name": "score", "label": "Счёт (Ч:К)", "field": "score_text", "align": "center"},
                        {"name": "action", "label": "Повтор (5.5)", "field": "game_id", "align": "center"},
                    ]
                    rows = []
                    for h in history_list:
                        w = h.result.winner
                        w_text = "Ничья" if w == "draw" else ("Черные" if w == "B" else "Красные")
                        p_b = h.players.get("B")
                        p_r = h.players.get("R")
                        b_name = p_b.name if p_b else "Черные"
                        r_name = p_r.name if p_r else "Красные"
                        rows.append({
                            "game_id": h.game_id,
                            "players_text": f"{b_name} против {r_name}",
                            "winner_text": w_text,
                            "score_text": f"{h.result.score2.B / 2:.1f} : {h.result.score2.R / 2:.1f}",
                        })
                    
                    hist_table = ui.table(columns=columns, rows=rows, row_key="game_id").classes("w-full shadow-xs border")
                    hist_table.add_slot(
                        "body-cell-action",
                        """
                        <q-td :props="props">
                            <q-btn dense flat color="primary" icon="movie" @click="() => $parent.$emit('replay', props.row.game_id)">
                                Смотреть
                            </q-btn>
                        </q-td>
                        """
                    )
                    hist_table.on("replay", lambda e: ui.navigate.to(f"/replay/{e.args}"))

            # ─────────────────────────────────────────────────────────────
            # 4. ВКЛАДКА РЕЙТИНГА (Часть 5.4)
            # ─────────────────────────────────────────────────────────────
            with ui.tab_panel("ranking").classes("p-0 pt-4"):
                ui.label("Рейтинг лучших игроков (Победа: 3, Ничья: 1, Поражение: 0)").classes(
                    "text-xl font-bold mb-4"
                )
                rankings = service.ranking()
                if not rankings:
                    ui.label("Рейтинговая таблица формируется по сетевым играм.").classes(
                        "text-slate-500 italic py-8 text-center w-full"
                    )
                else:
                    rank_cols = [
                        {"name": "rank", "label": "Место", "field": "rank", "align": "center"},
                        {"name": "name", "label": "Игрок", "field": "name", "align": "left"},
                        {"name": "wins", "label": "Побед", "field": "wins", "align": "center"},
                        {"name": "draws", "label": "Ничьих", "field": "draws", "align": "center"},
                        {"name": "losses", "label": "Поражений", "field": "losses", "align": "center"},
                        {"name": "points", "label": "Очки", "field": "points", "align": "center"},
                    ]
                    rank_rows = [
                        {
                            "rank": i + 1,
                            "name": r.player.name,
                            "wins": r.wins,
                            "draws": r.draws,
                            "losses": r.losses,
                            "points": r.points,
                        }
                        for i, r in enumerate(rankings)
                    ]
                    ui.table(columns=rank_cols, rows=rank_rows, row_key="name").classes("w-full shadow-xs border")

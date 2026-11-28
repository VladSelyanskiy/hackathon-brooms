"""Регистрация страниц NiceGUI поверх готового сервиса."""

from __future__ import annotations

from pathlib import Path

from nicegui import app as ng_app
from nicegui import ui

from contracts.contracts import GameService

STATIC_DIR = Path(__file__).parent / "static"


def register_pages(service: GameService) -> None:
    """Маршруты приложения. Один экземпляр сервиса на все страницы."""
    # Шрифты лежат локально: на защите интернета может не быть.
    if STATIC_DIR.exists():
        ng_app.add_static_files("/ui-static", str(STATIC_DIR))

    from ui.pages.lobby import render_lobby_page

    @ui.page("/")
    def index_page() -> None:
        render_lobby_page(service)

    # Экран игры и повтор подключаются следующими шагами.
    try:
        from ui.pages.game import render_game_page
    except ImportError:
        pass
    else:
        @ui.page("/game/{room_id}")
        def game_page(room_id: str) -> None:
            render_game_page(service, room_id)

    try:
        from ui.pages.replay import render_replay_page
    except ImportError:
        pass
    else:
        @ui.page("/replay/{game_id}")
        def replay_page(game_id: str) -> None:
            render_replay_page(service, game_id)

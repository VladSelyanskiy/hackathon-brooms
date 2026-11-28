"""Регистрация страниц NiceGUI поверх готового сервиса."""

from __future__ import annotations

from nicegui import ui

from contracts.contracts import GameService


def register_pages(service: GameService) -> None:
    """Маршруты приложения. Один экземпляр сервиса на все страницы."""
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

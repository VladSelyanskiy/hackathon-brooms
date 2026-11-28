from __future__ import annotations

from nicegui import ui
from contracts.contracts import GameService
from ui.pages.lobby import render_lobby_page
from ui.pages.game import render_game_page
from ui.pages.replay import render_replay_page


def register_pages(service: GameService):
    """Регистрирует маршруты NiceGUI поверх переданного экземпляра GameService."""

    @ui.page("/")
    def index_page():
        render_lobby_page(service)

    @ui.page("/game/{room_id}")
    def game_page(room_id: str):
        render_game_page(service, room_id)

    @ui.page("/replay/{game_id}")
    def replay_page(game_id: str):
        render_replay_page(service, game_id)

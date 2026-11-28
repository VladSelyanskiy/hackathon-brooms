from __future__ import annotations

import secrets
from nicegui import app
from contracts.contracts import Player


def get_current_player() -> Player:
    """Получить или инициализировать профиль игрока из сессии браузера."""
    if "player_id" not in app.storage.browser:
        app.storage.browser["player_id"] = secrets.token_hex(16)
    if "player_name" not in app.storage.browser:
        # Случайное имя по умолчанию
        app.storage.browser["player_name"] = f"Игрок_{secrets.token_hex(2).upper()}"

    pid = app.storage.browser["player_id"]
    name = app.storage.browser["player_name"][:32]
    return Player(id=pid, name=name)


def set_player_name(new_name: str) -> Player:
    cleaned = new_name.strip()[:32] or "Игрок"
    app.storage.browser["player_name"] = cleaned
    return get_current_player()

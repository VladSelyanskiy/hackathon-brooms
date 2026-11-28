"""Сессии и игроки.

Токен — 32 случайных байта в hex, хранится в браузере. Имя — подпись.
По токену получаем стабильный player_id: он не меняется между перезаходами,
поэтому рейтинг и история привязываются к человеку, а не к вкладке.
"""

from __future__ import annotations

import hashlib
import re
import secrets

from contracts.contracts import MAX_NAME_LENGTH, Player

# Токен: 64 строчных hex-символа (32 байта). Ровно как в контракте.
_TOKEN_RE = re.compile(r"^[a-f0-9]{64}$")


def new_token() -> str:
    """Сгенерировать новый токен игрока."""
    return secrets.token_hex(32)


def is_valid_token(token: object) -> bool:
    """Проверить формат токена. Используется на границе доверия."""
    return isinstance(token, str) and _TOKEN_RE.fullmatch(token) is not None


def player_from_token(token: str, name: str) -> Player:
    """Собрать Player из токена и имени.

    id — sha256 от токена, а не сам токен: секрет не должен попадать
    в историю, рейтинг и логи. Хеш стабилен, поэтому один человек —
    один id во всех партиях.
    """
    if not is_valid_token(token):
        raise ValueError("некорректный токен")
    clean = sanitize_name(name)
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return Player(id=digest, name=clean)


def sanitize_name(name: object) -> str:
    """Обрезать и подчистить имя. Пустое — заменить на «Игрок»."""
    if not isinstance(name, str):
        return "Игрок"
    clean = " ".join(name.split())[:MAX_NAME_LENGTH]
    return clean or "Игрок"

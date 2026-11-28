"""Игроки и сессии.

Идентичность в два уровня:
  - пользователь (app.storage.user) — постоянный игрок: имя, id для истории;
  - вкладка (app.storage.tab) — конкретное место за столом.

Почему user, а не browser: app.storage.browser — это зашифрованная cookie,
и писать в неё можно только ДО отправки ответа. Смена имени происходит уже
после загрузки страницы, поэтому запись в browser молча не сохраняется.
app.storage.user хранится на сервере и пишется в любой момент.

Зачем вкладка: две вкладки одного браузера делят cookie, поэтому по cookie
они неразличимы. А на защите первый сценарий — два окна рядом. Поэтому
каждая вкладка запоминает свой actor_id в момент входа в партию.

actor_id вкладки:
  - создал комнату  -> id пользователя (этот игрок попадёт в историю);
  - вошёл в чужую   -> id пользователя;
  - вошёл в свою же -> id пользователя + суффикс вкладки (второе место).
"""

from __future__ import annotations

import secrets

from nicegui import app
from contracts.contracts import Player, Room

ACTOR_KEY = "actor_id"


def _clean_name(name: object) -> str:
    if not isinstance(name, str):
        return "Игрок"
    return " ".join(name.split())[:32] or "Игрок"


def get_current_player() -> Player:
    """Постоянный игрок: имя и id для истории и рейтинга."""
    store = app.storage.user
    if "player_id" not in store:
        store["player_id"] = secrets.token_hex(16)
    if "player_name" not in store:
        store["player_name"] = f"Игрок_{secrets.token_hex(2).upper()}"
    return Player(id=store["player_id"], name=_clean_name(store["player_name"]))


def _tab() -> dict:
    """Хранилище вкладки. До подключения клиента недоступно."""
    return app.storage.tab


def get_actor_id() -> str:
    """Кем эта вкладка сидит за столом. По умолчанию — игрок пользователя."""
    base = get_current_player()
    try:
        return _tab().get(ACTOR_KEY) or base.id
    except RuntimeError:
        return base.id


def get_actor() -> Player:
    """Игрок текущей вкладки с её actor_id."""
    base = get_current_player()
    return Player(id=get_actor_id(), name=base.name)


def set_actor_id(actor_id: str) -> None:
    """Запомнить место за столом для этой вкладки."""
    _tab()[ACTOR_KEY] = actor_id


def actor_for_join(room: Room) -> Player:
    """Кем входить в комнату.

    Свою комнату занимаем вторым местом: id с суффиксом вкладки, иначе
    сервер не пустит (он запрещает играть с самим собой).
    """
    base = get_current_player()
    if room.host.id == base.id:
        suffix = _tab().get("tab_suffix")
        if suffix is None:
            suffix = secrets.token_hex(4)
            _tab()["tab_suffix"] = suffix
        return Player(id=f"{base.id}:{suffix}", name=base.name)
    return base


def set_player_name(new_name: str) -> Player:
    """Сохранить имя. Возвращает обновлённого игрока.

    Пишем в user-storage: browser-storage после отправки ответа недоступен
    для записи, и смена имени молча терялась.
    """
    app.storage.user["player_name"] = _clean_name(new_name)
    return get_current_player()

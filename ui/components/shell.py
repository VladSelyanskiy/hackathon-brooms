"""Общий каркас страниц: верхняя панель и контейнер."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from nicegui import ui

from contracts.contracts import Player
from ui import theme


def _mark() -> None:
    ui.html(
        '<svg width="16" height="16" viewBox="0 0 16 16" fill="none">'
        '<path d="M2 2h5v5H2z" fill="#2FD46B" opacity=".9"/>'
        '<path d="M9 2h5v5H9z" fill="#2FD46B" opacity=".45"/>'
        '<path d="M2 9h5v5H2z" fill="#2FD46B" opacity=".45"/>'
        '<path d="M9 9h5v5H9z" fill="#2FD46B" opacity=".2"/>'
        "</svg>"
    ).classes("hb-brand-mark").style("padding:0")


def topbar(player: Player, *, on_name_change=None, back_to: str | None = None) -> None:
    """Верхняя панель: бренд, имя игрока, возврат."""
    with ui.element("div").classes("hb-topbar"):
        with ui.element("div").classes("hb-brand"):
            if back_to:
                ui.button(icon="arrow_back", on_click=lambda: ui.navigate.to(back_to)) \
                    .props("flat round dense").style("color:#78859A;margin-right:2px")
            _mark()
            with ui.element("div").classes("hb-brand-text"):
                ui.html('<div class="hb-brand-title">Захват территории</div>')
                ui.html('<div class="hb-brand-sub">точки · стены · площадь</div>')

        with ui.element("div").classes("hb-topbar-right"):
            ui.html('<span class="hb-player-label">Игрок</span>')
            name = ui.input(value=player.name).props("dense borderless dark") \
                .classes("hb-name-field").style("width:150px")
            if on_name_change is not None:
                # Сохраняем на каждый ввод (дёшево), но не уведомляем:
                # иначе на слово «Анна» прилетает четыре тоста.
                name.on_value_change(lambda e: on_name_change(e.value, notify=False))
                # blur — generic-событие: у него нет .value, берём значение
                # у самого элемента, иначе AttributeError в обработчике.
                name.on("blur", lambda _: on_name_change(name.value, notify=True))


@contextmanager
def page(player: Player, *, on_name_change=None, back_to: str | None = None) -> Iterator[None]:
    """Каркас страницы: тема, панель, основной контейнер."""
    theme.install()
    with ui.element("div").classes("hb-app"):
        topbar(player, on_name_change=on_name_change, back_to=back_to)
        with ui.element("div").classes("hb-main"):
            yield
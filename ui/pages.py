"""Страницы NiceGUI. Заглушка-каркас, Гриша заменяет содержимое."""
from nicegui import ui


@ui.page("/")
def index() -> None:
    ui.label("Территории — здесь будет доска")

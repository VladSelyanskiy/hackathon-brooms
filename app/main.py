"""Точка входа: FastAPI + NiceGUI в одном процессе.

Запуск:
    .venv/bin/python -m uvicorn app.main:app --port 8080

NiceGUI монтируется в FastAPI через ui.run_with. Между бэкендом и UI нет HTTP:
страницы Гриши вызывают методы Service напрямую, в том же процессе.

Переменные окружения:
    APP_STORE   путь к файлу истории (по умолчанию data/history.json)
    APP_REAL    "1" — использовать настоящие core и ai вместо заглушек
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.service import Service
from app.stubs import AiStub, CoreStub, load_real
from app.store import Store, StoreError

TICK_MS = 200
"""Как часто проверять дедлайны. 200 мс достаточно для таймера на ход."""


def build_service() -> Service:
    """Собрать Service с хранилищем и правильными движками."""
    store_path = os.environ.get("APP_STORE", "data/history.json")
    try:
        store: Store | None = Store(store_path)
    except StoreError:
        # Битый файл не должен ронять сервер: играем без истории,
        # но в лог пишем явно.
        print(f"[app] ВНИМАНИЕ: хранилище недоступно ({store_path}), история отключена")
        store = None

    if os.environ.get("APP_REAL") == "1":
        real = load_real()
        if real is None:
            print("[app] APP_REAL=1, но core/ai не найдены — работаю на заглушках")
            core, ai = CoreStub(), AiStub()
        else:
            core, ai = real
            print("[app] используются настоящие core и ai")
    else:
        core, ai = CoreStub(), AiStub()
        print("[app] заглушки core и ai (APP_REAL=1 чтобы включить настоящие)")

    return Service(core=core, ai=ai, store=store)


service = build_service()

_ticker: asyncio.Task[None] | None = None


async def _tick_loop() -> None:
    """Серверный таймер: передаёт ход, если время вышло.

    Именно серверный, а не ui.timer: партия должна продолжаться,
    даже если оба игрока закрыли вкладку.
    """
    while True:
        await asyncio.sleep(TICK_MS / 1000)
        for room_id in list(service.rooms):
            try:
                await service.expire_if_needed(room_id, service.now())
            except Exception as exc:  # noqa: BLE001 — таймер не должен падать
                print(f"[app] ошибка таймера в комнате {room_id}: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _ticker
    _ticker = asyncio.create_task(_tick_loop())
    print(f"[app] сервер запущен, комнат: {len(service.rooms)}")
    yield
    if _ticker is not None:
        _ticker.cancel()
        try:
            await _ticker
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Территории", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, object]:
    """Проверка живости. Используется в тестах и при запуске."""
    return {
        "ok": True,
        "rooms": len(service.rooms),
        "lobby": len(service.list_rooms()),
        "store": service.store is not None,
    }


def mount_ui() -> None:
    """Смонтировать NiceGUI. Отдельная функция — чтобы можно было
    запускать тесты без UI и без NiceGUI в зависимостях."""
    from nicegui import ui

    ui.run_with(
        app,
        mount_path="/",
        storage_secret=os.environ.get("APP_SECRET", "territory-hackathon-secret-32-chars-min"),
        title="Захват территории",
        dark=True,
    )


if __name__ == "__main__":
    import uvicorn

    mount_ui()
    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="info")

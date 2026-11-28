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
    """Собрать Service с хранилищем и правильными движками.

    Заглушки включаются только явно: APP_CORE=stub. По умолчанию сервер
    требует настоящие core/ai и падает, если их нет. Молчаливый fallback
    опасен: игра запустится без правил, и это выяснится на защите.
    """
    store_path = os.environ.get("APP_STORE", "data/history.json")
    try:
        store: Store | None = Store(store_path)
    except StoreError as exc:
        # Битый файл: падаем, а не теряем историю молча.
        raise SystemExit(
            f"Хранилище истории повреждено: {exc}\n"
            f"Почините или удалите {store_path}, либо задайте другой APP_STORE."
        ) from exc

    if os.environ.get("APP_CORE") == "stub":
        core, ai = CoreStub(), AiStub()
        print("[app] ВНИМАНИЕ: заглушки core/ai (APP_CORE=stub)")
    else:
        real = load_real()
        if real is None:
            raise SystemExit(
                "core/ и ai/ не найдены. Положите их в корень репозитория "
                "или запустите с APP_CORE=stub для работы без правил."
            )
        core, ai = real
        print("[app] используются настоящие core и ai")

    return Service(core=core, ai=ai, store=store)


service = build_service()

_ticker: asyncio.Task[None] | None = None


async def _tick_loop() -> None:
    """Серверный таймер: передаёт ход, если время вышло, и пишет историю.

    Именно серверный, а не ui.timer: партия должна продолжаться,
    даже если оба игрока закрыли вкладку.
    """
    tick = 0
    while True:
        await asyncio.sleep(TICK_MS / 1000)
        tick += 1

        for room_id in list(service.rooms):
            try:
                await service.expire_if_needed(room_id, service.now())
            except Exception as exc:  # noqa: BLE001 — таймер не должен падать
                print(f"[app] ошибка таймера в комнате {room_id}: {exc}")

        # Сохранение истории вне блокировки комнат: fsync не должен
        # останавливать игру.
        try:
            await service.flush_pending_saves()
        except Exception as exc:  # noqa: BLE001
            print(f"[app] ошибка записи истории: {exc}")

        # Раз в минуту убираем давно завершённые комнаты из памяти
        if tick % 300 == 0:
            removed = service.cleanup_finished()
            if removed:
                print(f"[app] очищено комнат: {removed}")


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
    """Смонтировать NiceGUI в FastAPI.

    Вызывается на импорте, а не только под __main__: иначе документированный
    запуск `uvicorn app.main:app` поднимает сервер без UI, и `/` отдаёт 404.
    """
    # Импортируем как ng_ui: наш пакет называется ui/ и при `import ui.pages`
    # имя `ui` в этом модуле перезапишется пакетом, а не nicegui.ui.
    from nicegui import ui as ng_ui

    secret = os.environ.get("APP_SECRET")
    if not secret or len(secret) < 32:
        raise SystemExit(
            "APP_SECRET обязателен и должен быть не короче 32 символов. "
            "Сгенерировать: python3 -c 'import secrets;print(secrets.token_hex(32))'"
        )

    # Страницы Гриши. Регистрируются на тот же service, что и API:
    # одна точка входа, одно состояние. run_ui.py больше не нужен.
    try:
        from ui.mount import register_pages  # type: ignore[import-not-found]
    except ImportError:
        print("[app] ui/mount.py не найден — UI не зарегистрирован")
    else:
        register_pages(service)
        print("[app] UI зарегистрирован")

    ng_ui.run_with(
        app,
        mount_path="/",
        storage_secret=secret,
        title="Захват территории",
        dark=True,
    )


mount_ui()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="info")

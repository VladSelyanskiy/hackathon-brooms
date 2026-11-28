from __future__ import annotations

from fastapi import FastAPI
from nicegui import ui
from contracts.skeleton import CoreStub, AiStub, ServiceStub
from ui.mount import register_pages

app = FastAPI()

core = CoreStub()
ai = AiStub()
service = ServiceStub(core, ai)

# Регистрация страниц UI
register_pages(service)

# Монтирование NiceGUI в FastAPI
ui.run_with(app, mount_path="/", storage_secret="hakatoon_dots_secret_2026")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("run_ui:app", host="0.0.0.0", port=8080, reload=False)

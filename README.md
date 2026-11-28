# hackathon-brooms

Игра «захват территории» — региональный хакатон Сбера и ВоГУ, Вологда, 28.11.2026.

## Запуск

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

export APP_SECRET=$(python3 -c 'import secrets;print(secrets.token_hex(32))')
export APP_CORE=stub          # пока core/ и ai/ не готовы
.venv/bin/python -m uvicorn app.main:app --port 8080
```

Открыть http://localhost:8080 — там UI. `GET /health` — проверка живости.

Без `APP_CORE=stub` сервер потребует настоящие `core/` и `ai/` и упадёт,
если их нет. Это намеренно: молчаливый запуск без правил опасен.

## Структура

| Папка | Кто | Что |
|---|---|---|
| `contracts/` | все | Типы и протоколы. `contracts.py` — единственный контракт между модулями |
| `app/` | Арсений | Бэкенд: комнаты, ходы, таймеры, история, рейтинг |
| `ui/` | Гриша | NiceGUI-страницы |
| `core/` | Андрей | Правила игры, валидатор границ |
| `ai/` | Влад | Три стратегии ИИ |

Документация: `contracts/README.md` (схема за 5 минут), `docs/BACKEND_PLAN.md`.

## Тесты

```bash
.venv/bin/python -m pytest -q          # 70 тестов бэкенда
python3 -B -m contracts.skeleton       # 44 проверки стыковки контрактов
```

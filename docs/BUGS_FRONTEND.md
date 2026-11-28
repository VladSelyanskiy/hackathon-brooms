# Баги во фронтенде (зона Гриши)

Найдены при прогонах бэка. Бэк работает — падает UI.

## 1. Смена имени игрока падает

**Где:** `ui/state.py:23`, вызывается из `ui/pages/lobby.py:44`

**Симптом:** вводишь имя в лобби — в логе `TypeError`, имя не сохраняется,
уведомление «Имя сохранено» не появляется.

```
TypeError: the response to the browser has already been built,
so modifications cannot be sent back anymore
```

**Причина:** `app.storage.browser` пишется в обработчике события. NiceGUI
разрешает менять его только до отправки ответа браузеру.

**Фикс:** использовать `app.storage.user` вместо `app.storage.browser`.
Документация NiceGUI прямо это советует: user можно менять в любой момент,
он хранится на сервере и не уходит в cookie.

```python
def get_current_player() -> Player:
    if "player_id" not in app.storage.user:
        app.storage.user["player_id"] = secrets.token_hex(16)
    if "player_name" not in app.storage.user:
        app.storage.user["player_name"] = f"Игрок_{secrets.token_hex(2).upper()}"
    return Player(id=app.storage.user["player_id"],
                  name=app.storage.user["player_name"][:32])

def set_player_name(new_name: str) -> Player:
    app.storage.user["player_name"] = new_name.strip()[:32] or "Игрок"
    return get_current_player()
```

## 2. Страница повтора падает

**Где:** `ui/pages/replay.py:74`

**Симптом:** в истории нажать «СМОТРЕТЬ» → `500 Server error`,
`ValueError: Invalid value: 800`.

**Причина:** `ui.select(options={300:..., 600:..., 1000:..., 1500:...}, value=800)`.
Значение `800` отсутствует в списке — Quasar падает на невалидном значении.

**Фикс:** либо добавить 800 в options, либо поставить `value=600`.

## 3. Вёрстка ломается на узком окне

**Где:** `ui/pages/lobby.py` — карточки комнат и кнопки

**Симптом:** при ширине окна 800px кнопка «СОЗДАТЬ КОМНАТУ» уезжает
за правый край (x=1394). Мышью не достать.

**Причина:** фиксированные ширины без адаптива.

**Фикс:** заменить фиксированные `w-[...]` на `w-full max-w-...`,
добавить `flex-wrap` на строки с кнопками.

**Почему важно:** на защите окно проектора может быть уже, чем 1400px.

## Что проверено и работает

- лобби: список комнат, создание, подключение
- доска: клик по узлу, постановка точки, завершение хода
- таймер: обратный отсчёт и передача хода
- история: запись партии, таблица с результатом
- повтор: данные корректны (7 кадров, точки накапливаются) — падает только UI

## Как воспроизвести

```bash
export APP_SECRET=$(python3 -c 'import secrets;print(secrets.token_hex(32))')
export APP_STORE=/tmp/h.json
.venv/bin/python -m uvicorn app.main:app --port 8080
```

1. Ввести имя в лобби → баг 1
2. Создать сетевую комнату, доиграть, открыть историю, нажать «СМОТРЕТЬ» → баг 2
3. Сузить окно до 800px → баг 3

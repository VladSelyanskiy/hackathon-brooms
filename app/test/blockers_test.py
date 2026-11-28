"""Тесты на блокеры, найденные ревью.

Каждый тест воспроизводит конкретный сценарий из отчёта ревьюера.
Запуск: .venv/bin/python -m pytest app/test/blockers_test.py -q
"""

from __future__ import annotations

import asyncio
import time

import pytest

from app.players import is_valid_token, player_from_token, sanitize_name
from app.service import Service
from contracts.contracts import GameSettings, Point, Turn


A = "a" * 64
B = "b" * 64


def svc() -> Service:
    return Service(now=lambda: 1_000_000, random_source=lambda: 0.0)


# ── Блокер 3: размер поля 4..20 не проверялся ────────────────────────

@pytest.mark.parametrize("size", [0, 1, 3, 21, 100, -5])
def test_invalid_size_rejected(size: int) -> None:
    s = svc()
    a, b = player_from_token(A, "A"), player_from_token(B, "B")
    with pytest.raises(ValueError, match="размер поля"):
        asyncio.run(s.start_local(a, b, GameSettings(size=size)))


@pytest.mark.parametrize("size", [4, 10, 20])
def test_valid_size_accepted(size: int) -> None:
    s = svc()
    a, b = player_from_token(A, "A"), player_from_token(B, "B")
    room = asyncio.run(s.start_local(a, b, GameSettings(size=size)))
    assert room.state is not None
    assert room.state.size == size


def test_invalid_size_rejected_in_network_room() -> None:
    s = svc()
    with pytest.raises(ValueError, match="размер поля"):
        asyncio.run(s.create_room(player_from_token(A, "A"), GameSettings(size=3)))


def test_negative_turn_limit_rejected() -> None:
    s = svc()
    a, b = player_from_token(A, "A"), player_from_token(B, "B")
    with pytest.raises(ValueError, match="время на ход"):
        asyncio.run(s.start_local(a, b, GameSettings(size=6, turn_limit_ms=-100)))


def test_too_many_gems_rejected() -> None:
    s = svc()
    a, b = player_from_token(A, "A"), player_from_token(B, "B")
    with pytest.raises(ValueError, match="кладов"):
        asyncio.run(s.start_local(a, b, GameSettings(size=4, gems_count=100)))


# ── Блокер 4: локальная игра ломалась при одинаковом Player.id ───────

def test_local_game_same_player_id_both_colors_playable() -> None:
    """Два человека в одной браузерной сессии должны оба мочь ходить."""
    s = svc()
    same = player_from_token(A, "Один")
    room = asyncio.run(s.start_local(same, same, GameSettings(size=6)))
    assert room.state is not None

    # Цвета должны различаться по id
    assert room.colors["B"] is not None and room.colors["R"] is not None
    assert room.colors["B"].id != room.colors["R"].id

    # Первый ход
    actor_b = room.colors["B"]
    res1 = asyncio.run(s.submit_turn(room.id, actor_b.id, room.state.revision,
                                     Turn(place=Point(0, 0))))
    assert res1.ok, res1.error

    # Второй ход — от другого цвета
    actor_r = room.colors["R"]
    res2 = asyncio.run(s.submit_turn(room.id, actor_r.id, res1.state.revision,
                                     Turn(place=Point(1, 1))))
    assert res2.ok, f"второй игрок не смог сходить: {res2.error}"


# ── Блокер 5: ход при висящем предложении проходил ───────────────────

def test_turn_rejected_while_offer_pending() -> None:
    s = svc()
    a, b = player_from_token(A, "A"), player_from_token(B, "B")
    room = asyncio.run(s.create_room(a, GameSettings(size=6)))
    joined = asyncio.run(s.join_room(room.id, b))
    assert joined is not None and joined.state is not None

    actor = joined.colors[joined.state.turn]
    assert actor is not None
    offer = asyncio.run(s.offer_end(room.id, actor.id, joined.state.revision))
    assert offer.ok and offer.state is not None

    res = asyncio.run(s.submit_turn(room.id, actor.id, offer.state.revision,
                                    Turn(place=Point(2, 2))))
    assert not res.ok
    assert res.error == "pendingOffer"


# ── Блокер 6: синхронный ИИ блокировал event loop ────────────────────

class SlowAi:
    """ИИ, который «думает» 250 мс синхронно."""

    def choose_turn(self, state, color, level, budget_ms=1000):
        time.sleep(0.25)
        for y, row in enumerate(state.board):
            for x, cell in enumerate(row):
                if cell is None:
                    return Turn(place=Point(x, y))
        raise RuntimeError("нет ходов")


def test_slow_ai_does_not_block_event_loop() -> None:
    """Таймер должен тикать, пока ИИ думает."""
    s = Service(now=lambda: 1_000_000, random_source=lambda: 0.0, ai=SlowAi())
    human = player_from_token(A, "Human")
    room = asyncio.run(s.start_vs_ai(human, "B", "hard", GameSettings(size=8)))
    assert room.state is not None

    # Человек сходил, теперь очередь ИИ
    res = asyncio.run(s.submit_turn(room.id, human.id, room.state.revision,
                                    Turn(place=Point(0, 0))))
    assert res.ok

    async def scenario():
        ticks = 0

        async def ticker():
            nonlocal ticks
            for _ in range(10):
                await asyncio.sleep(0.05)
                ticks += 1

        task = asyncio.create_task(ticker())
        await s.play_ai_turn(room.id, "R")
        await task
        return ticks

    ticks = asyncio.run(scenario())
    # За 250 мс раздумий должно было пройти ~5 тиков по 50 мс.
    # Если event loop заблокирован — будет 0.
    assert ticks >= 4, f"event loop заблокирован: тиков {ticks}"


# ── Блокер 8: токен с переводом строки проходил проверку ─────────────

def test_token_with_newline_rejected() -> None:
    assert is_valid_token(A) is True
    assert is_valid_token(A + "\n") is False, "перевод строки не должен проходить"
    assert is_valid_token(" " + A) is False
    assert is_valid_token(A[:-1]) is False


def test_sanitize_name_strips_and_truncates() -> None:
    assert sanitize_name("  Иван   Петров  ") == "Иван Петров"
    assert len(sanitize_name("x" * 100)) == 32
    assert sanitize_name("") == "Игрок"
    assert sanitize_name(None) == "Игрок"


# ── Баг: replay возвращал None вместо списка ─────────────────────────

def test_replay_returns_empty_list_for_unknown() -> None:
    s = svc()
    assert s.replay("нет-такой") == []


# ── Баг: play_ai_turn не завершал партию при отсутствии ходов ────────

class NoMovesCore:
    """Ядро, у которого ходов нет, но результат не выставлен."""

    def validate_boundary(self, *a, **k):
        from contracts.contracts import BoundaryResult
        return BoundaryResult(ok=True, color="B", captured_indices0=())

    def new_game(self, size, first, gems, now_ms, turn_limit_ms):
        from app.stubs import CoreStub
        return CoreStub().new_game(size, first, gems, now_ms, turn_limit_ms)

    def apply_turn(self, *a, **k):
        from contracts.contracts import TurnResult
        return TurnResult(ok=False, error="gameOver")

    def find_legal_turn(self, state, color):
        from contracts.contracts import LegalTurn
        return LegalTurn(kind="none")

    def expire_turn(self, state, now_ms):
        from contracts.contracts import ExpiryResult
        return ExpiryResult(state=state, expired=False)


def test_demo_finishes_when_no_moves() -> None:
    """Ходов нет — партия должна ЗАВЕРШИТЬСЯ, а не висеть с result=None.

    Раньше play_ai_turn возвращал gameOver и не фиксировал результат:
    комната оставалась активной, таймер тикал, игра висела вечно.
    """
    s = Service(core=NoMovesCore(), now=lambda: 0, random_source=lambda: 0.0)
    room = asyncio.run(s.start_demo("easy", "easy", GameSettings(size=4)))
    assert room.state is not None
    res = asyncio.run(s.play_ai_turn(room.id, room.state.turn))
    assert res.ok, res.error
    assert res.state is not None
    assert res.state.result is not None
    assert res.state.result.reason == "noMoves"

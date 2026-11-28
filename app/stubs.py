"""Заглушки ядра и ИИ — только на время, пока Андрей и Влад не отдали код.

Переключение: APP_CORE=stub в app/main.py. По умолчанию сервер требует
настоящие core/ai и падает, если их нет — молчаливый fallback опасен,
игра запустится без правил и это выяснится только на защите.
"""

from __future__ import annotations

import random
import time
from dataclasses import replace

from contracts.contracts import (
    BoundaryResult,
    CoreApi,
    ExpiryResult,
    GameState,
    LegalTurn,
    Point,
    Score,
    Turn,
    TurnResult,
)


class CoreStub:
    """Минимальные правила: постановка точки и передача хода.

    Намеренно НЕ реализует захват, стены и подсчёт площади. Нужен только
    чтобы бэк можно было писать и тестировать, не дожидаясь Андрея.
    """

    def validate_boundary(self, board, territories, candidate):
        if len(candidate) < 3:
            return BoundaryResult(ok=False, error="Not neighbors")
        return BoundaryResult(ok=True, color="B", captured_indices0=())

    def new_game(self, size, first, gems, now_ms, turn_limit_ms):
        board = tuple(tuple(None for _ in range(size + 1)) for _ in range(size + 1))
        deadline = now_ms + turn_limit_ms if turn_limit_ms else None
        return GameState(
            size=size, board=board, territories=(), turn=first, turn_number=1,
            extra_turn=False, gems=gems, score2=Score(), result=None,
            end_offer=None, turn_limit_ms=turn_limit_ms, deadline_ms=deadline,
            revision=0,
        )

    def apply_turn(self, state, color, turn, now_ms):
        if state.result is not None:
            return TurnResult(ok=False, error="gameOver")
        if color != state.turn:
            return TurnResult(ok=False, error="wrongTurn")
        if turn.place is None and turn.wall is None:
            return TurnResult(ok=False, error="invalidWall")

        board = [list(row) for row in state.board]
        if turn.place is not None:
            if not (0 <= turn.place.x <= state.size and 0 <= turn.place.y <= state.size):
                return TurnResult(ok=False, error="outOfBounds")
            if board[turn.place.y][turn.place.x] is not None:
                return TurnResult(ok=False, error="occupied")
            board[turn.place.y][turn.place.x] = color

        nxt = "R" if color == "B" else "B"
        deadline = now_ms + state.turn_limit_ms if state.turn_limit_ms else None
        new_state = replace(
            state, board=tuple(tuple(r) for r in board), turn=nxt,
            turn_number=state.turn_number + 1, extra_turn=False,
            deadline_ms=deadline, revision=state.revision + 1,
        )
        return TurnResult(ok=True, state=new_state)

    def find_legal_turn(self, state, color):
        for y, row in enumerate(state.board):
            for x, cell in enumerate(row):
                if cell is None:
                    return LegalTurn(kind="found", turn=Turn(place=Point(x, y)))
        return LegalTurn(kind="none")

    def expire_turn(self, state, now_ms):
        if state.deadline_ms is None or now_ms < state.deadline_ms:
            return ExpiryResult(state=state, expired=False)
        nxt = "R" if state.turn == "B" else "B"
        deadline = now_ms + state.turn_limit_ms if state.turn_limit_ms else None
        return ExpiryResult(expired=True, state=replace(
            state, turn=nxt, turn_number=state.turn_number + 1,
            deadline_ms=deadline, revision=state.revision + 1,
        ))


class AiStub:
    """Первый свободный узел. Легально, но играть невозможно — это заглушка."""

    def choose_turn(self, state, color, level, budget_ms=1000):
        for y, row in enumerate(state.board):
            for x, cell in enumerate(row):
                if cell is None:
                    return Turn(place=Point(x, y))
        raise RuntimeError("нет ходов — сервис не должен был вызывать ИИ")


def load_real() -> tuple[CoreApi, object] | None:
    """Попробовать загрузить настоящие core и ai.

    Возвращает None, если их ещё нет в репозитории. Это нормальная ситуация
    до 12:20 — бэк работает на заглушках.
    """
    try:
        import ai as ai_mod  # type: ignore[import-not-found]
        import core as core_mod  # type: ignore[import-not-found]
    except ImportError:
        return None

    class _Core:
        validate_boundary = staticmethod(core_mod.validate_boundary)
        new_game = staticmethod(core_mod.new_game)
        apply_turn = staticmethod(core_mod.apply_turn)
        find_legal_turn = staticmethod(core_mod.find_legal_turn)
        expire_turn = staticmethod(core_mod.expire_turn)

    class _Ai:
        choose_turn = staticmethod(ai_mod.choose_turn)

    return _Core(), _Ai()

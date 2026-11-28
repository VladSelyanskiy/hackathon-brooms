"""Сериализация GameState в JSON и обратно.

Нужна для повтора (часть 5.5): кадры партии хранятся на диске, а GameState —
это вложенные frozen dataclass'ы с frozenset и tuple. json.dumps их не умеет.

Формат намеренно плоский и явный, без asdict(): asdict разворачивает
frozenset в список и теряет тип при обратном чтении.
"""

from __future__ import annotations

from typing import Any

from contracts.contracts import (
    CellCoverage,
    Color,
    GameResult,
    GameState,

    Point,
    Score,
    Territory,
    Turn,
)


# ───────────────────────────── запись ───────────────────────────────

def point_to(p: Point) -> dict[str, int]:
    return {"x": p.x, "y": p.y}


def territory_to(t: Territory) -> dict[str, Any]:
    return {
        "owner": t.owner,
        "boundary": [point_to(p) for p in t.boundary],
        "area2": t.area2,
        "cells": [{"x": c.x, "y": c.y, "halves": c.halves} for c in t.cells],
    }


def result_to(r: GameResult) -> dict[str, Any]:
    return {
        "reason": r.reason,
        "winner": r.winner,
        "score2": {"B": r.score2.B, "R": r.score2.R},
    }


def state_to(s: GameState) -> dict[str, Any]:
    return {
        "size": s.size,
        "board": [
            [cell for cell in row] for row in s.board
        ],
        "territories": [territory_to(t) for t in s.territories],
        "turn": s.turn,
        "turnNumber": s.turn_number,
        "extraTurn": s.extra_turn,
        "gems": [point_to(g) for g in sorted(s.gems, key=lambda p: (p.y, p.x))],
        "score2": {"B": s.score2.B, "R": s.score2.R},
        "result": result_to(s.result) if s.result is not None else None,
        "endOffer": s.end_offer,
        "turnLimitMs": s.turn_limit_ms,
        "deadlineMs": s.deadline_ms,
        "revision": s.revision,
    }


# ───────────────────────────── чтение ───────────────────────────────

def point_from(d: dict[str, Any]) -> Point:
    return Point(x=int(d["x"]), y=int(d["y"]))


def territory_from(d: dict[str, Any]) -> Territory:
    return Territory(
        owner=d["owner"],
        boundary=tuple(point_from(p) for p in d["boundary"]),
        area2=int(d["area2"]),
        cells=tuple(
            CellCoverage(x=int(c["x"]), y=int(c["y"]), halves=int(c["halves"]))
            for c in d["cells"]
        ),
    )


def result_from(d: dict[str, Any] | None) -> GameResult | None:
    if d is None:
        return None
    return GameResult(
        reason=d["reason"],
        winner=d["winner"],
        score2=Score(B=int(d["score2"]["B"]), R=int(d["score2"]["R"])),
    )


def state_from(d: dict[str, Any]) -> GameState:
    return GameState(
        size=int(d["size"]),
        board=tuple(
            tuple(cell if cell in ("B", "R") else None for cell in row)
            for row in d["board"]
        ),
        territories=tuple(territory_from(t) for t in d["territories"]),
        turn=d["turn"],
        turn_number=int(d["turnNumber"]),
        extra_turn=bool(d["extraTurn"]),
        gems=frozenset(point_from(g) for g in d["gems"]),
        score2=Score(B=int(d["score2"]["B"]), R=int(d["score2"]["R"])),
        result=result_from(d["result"]),
        end_offer=d["endOffer"],
        turn_limit_ms=d["turnLimitMs"],
        deadline_ms=d["deadlineMs"],
        revision=int(d["revision"]),
    )


# ───────────────────────────── Turn ─────────────────────────────────

def turn_to(t: Turn) -> dict[str, Any]:
    return {
        "place": point_to(t.place) if t.place is not None else None,
        "wall": [point_to(p) for p in t.wall] if t.wall is not None else None,
    }


def turn_from(d: dict[str, Any]) -> Turn:
    wall = d.get("wall")
    return Turn(
        place=point_from(d["place"]) if d.get("place") else None,
        wall=tuple(point_from(p) for p in wall) if wall else None,
    )

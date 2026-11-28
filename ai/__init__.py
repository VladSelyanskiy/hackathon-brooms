"""AI strategies for Brooms.

Public contract: choose_turn(state, color, level, budget_ms=1000) -> Turn.
Levels implemented here: easy (level 1) and medium (level 2).
"""
from .strategy import choose_turn

__all__ = ["choose_turn"]

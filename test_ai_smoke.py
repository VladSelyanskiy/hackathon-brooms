"""Quick legality smoke test for all AI levels."""
from core.game import new_game, apply_turn
from contracts.contracts import Point
from ai import choose_turn



state = new_game(6, 'B', frozenset({Point(2, 2)}), 0, None)
levels = ('easy', 'medium', 'hard')
for i in range(24):
    color = state.turn
    level = levels[i % len(levels)]
    turn = choose_turn(state, color, level, 150)
    result = apply_turn(state, color, turn, 0)
    assert result.ok, (i, level, turn, result.error)
    state = result.state
print('24 alternating easy/medium/hard legal moves: OK')

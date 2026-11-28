# Core rules

The `core` package implements Andrey's rule-engine zone from `contracts/contracts.py`.
Public functions are exported from `core`:


- `validate_boundary(board, territories, candidate)`
- `new_game(size, first, gems, now_ms, turn_limit_ms)`
- `apply_turn(state, color, turn, now_ms)`
- `find_legal_turn(state, color)`
- `expire_turn(state, now_ms)`

All transitions return immutable contract objects and never mutate the input state.
The geometry is integer-based and samples each cell at a 3×3 quarter-grid for
coverage/inclusion masks, avoiding floating-point polygon predicates.

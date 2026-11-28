"""Immutable game-state transitions."""
from __future__ import annotations
from dataclasses import replace
from contracts.contracts import (GameState, GameResult, Score, Turn, TurnResult, Point,
                               Territory, ExpiryResult, cell_score2)
from .boundary import validate_boundary
from .geometry import point_location, polygon_area2, coverage_cells
from .score import score_territories

def new_game(size, first, gems, now_ms, turn_limit_ms):
    if not 1<=size<=20: raise ValueError('size must be 1..20')
    if first not in ('B','R'): raise ValueError('first must be B or R')
    board=tuple(tuple(None for _ in range(size+1)) for _ in range(size+1))
    deadline=now_ms+turn_limit_ms if turn_limit_ms else None
    return GameState(size=size,board=board,territories=(),turn=first,turn_number=1,
        extra_turn=False,gems=frozenset(gems),score2=Score(),result=None,end_offer=None,
        turn_limit_ms=turn_limit_ms,deadline_ms=deadline,revision=0)

def _inside_points(poly, board):
    result=[]
    for y,row in enumerate(board):
        for x,color in enumerate(row):
            if color is not None and point_location(Point(x,y),poly)==2:
                result.append(Point(x,y))
    return result

def _check_no_moves(state: GameState, next_color: str) -> GameState:
    """Объявить конец игры, если у следующего игрока нет хода.

    Вызывать после КАЖДОГО принятого хода. Раньше проверка стояла только
    в ветке со стеной и только на полной доске, поэтому партия, кончившаяся
    обычной постановкой точки, висела с result=None.

    Про 'unknown': поиск цикла экспоненциален и на плотной доске упирается
    в лимит. Это НЕ доказательство, что ход есть, но и не доказательство,
    что его нет. Раньше партия в этом случае висела навсегда: ходов нет,
    а конец не объявлен. Считаем свободный узел ходом (он всегда легален),
    а если свободных узлов нет — ищем долго; не нашли — заканчиваем.
    Доска заполнена, значит продолжать физически нечем.
    """
    from .legal import find_legal_turn

    # Свободный узел — всегда легальный ход, поиск не нужен.
    for row in state.board:
        if None in row:
            return state

    legal = find_legal_turn(state, next_color, limit_ms=1000)
    if legal.kind == 'found':
        return state

    b, r = state.score2.B, state.score2.R
    winner = 'B' if b > r else 'R' if r > b else 'draw'
    return replace(state, result=GameResult(reason='noMoves', winner=winner,
                                            score2=state.score2),
                   deadline_ms=None, revision=state.revision + 1)


def apply_turn(state: GameState,color,turn: Turn,now_ms) -> TurnResult:
    if state.result is not None: return TurnResult(ok=False,error='gameOver')
    if state.end_offer is not None: return TurnResult(ok=False,error='pendingOffer')
    if color!=state.turn: return TurnResult(ok=False,error='wrongTurn')
    if turn.place is None and turn.wall is None: return TurnResult(ok=False,error='invalidWall')
    board=[list(row) for row in state.board]
    if turn.place is not None:
        p=turn.place
        if not (0<=p.x<=state.size and 0<=p.y<=state.size): return TurnResult(ok=False,error='outOfBounds')
        if board[p.y][p.x] is not None: return TurnResult(ok=False,error='occupied')
        board[p.y][p.x]=color
    if turn.wall is None:
        # A placement without a wall is a legal ordinary turn.
        next_color='R' if color=='B' else 'B'
        deadline=now_ms+state.turn_limit_ms if state.turn_limit_ms else None
        updated=replace(state,board=tuple(tuple(row) for row in board),turn=next_color,
            turn_number=state.turn_number+1,extra_turn=False,deadline_ms=deadline,revision=state.revision+1)
        # Конец игры надо проверять и здесь: последний ход партии почти всегда
        # ставит точку без стены. Без этой проверки доска заполнялась, а result
        # оставался None — партия висела навсегда.
        return TurnResult(ok=True,state=_check_no_moves(updated,next_color))
    wall=tuple(turn.wall)
    if len(wall)<3: return TurnResult(ok=False,error='invalidWall')
    if turn.place is not None and wall[0]!=turn.place: return TurnResult(ok=False,error='invalidWall')
    for p in wall:
        if not (0<=p.x<=state.size and 0<=p.y<=state.size): return TurnResult(ok=False,error='outOfBounds')
        if board[p.y][p.x] is None: return TurnResult(ok=False,error='wrongColor')
        if board[p.y][p.x]!=color: return TurnResult(ok=False,error='wrongColor')
    verdict=validate_boundary(board,state.territories,wall)
    if not verdict.ok: return TurnResult(ok=False,error='invalidWall')
    # Prevent a new wall from covering the player's own or opponent's existing territory.
    from .boundary import candidate_inside_old
    if any(candidate_inside_old(wall,t,state.size) for t in state.territories):
        return TurnResult(ok=False,error='wallInsideOwn' if any(t.owner==color and candidate_inside_old(wall,t,state.size) for t in state.territories) else 'wallInsideEnemy')
    territories=list(state.territories)
    captured=set(verdict.captured_indices0)
    # Remove captured territories; points strictly inside are recolored.
    for p in _inside_points(wall,board): board[p.y][p.x]=color
    kept=[t for i,t in enumerate(territories) if i not in captured]
    new_territory=Territory(owner=color,boundary=wall,area2=polygon_area2(wall),cells=coverage_cells(wall,state.size))
    kept.append(new_territory)
    kept=tuple(kept)
    scores=score_territories(kept,state.gems)
    extra=bool(not state.extra_turn)
    next_color=color if extra else ('R' if color=='B' else 'B')
    deadline=now_ms+state.turn_limit_ms if state.turn_limit_ms else None
    updated=replace(state,board=tuple(tuple(row) for row in board),territories=kept,score2=scores,
        turn=next_color,turn_number=state.turn_number+1,extra_turn=extra if next_color==color else False,
        deadline_ms=deadline,revision=state.revision+1)
    # With open nodes, a legal ordinary move always exists. Only report terminal if board is full.
    # Конец игры проверяем всегда, а не только на полной доске:
    # у следующего игрока может не быть хода и при свободных узлах,
    # если все они отрезаны чужими территориями.
    updated=_check_no_moves(updated,next_color)
    return TurnResult(ok=True,state=updated)

def expire_turn(state: GameState, now_ms: int) -> ExpiryResult:
    if state.deadline_ms is None or now_ms < state.deadline_ms or state.result is not None:
        return ExpiryResult(state=state,expired=False)
    next_color='R' if state.turn=='B' else 'B'
    deadline=now_ms+state.turn_limit_ms if state.turn_limit_ms else None
    updated=replace(state,turn=next_color,turn_number=state.turn_number+1,extra_turn=False,
                   deadline_ms=deadline,revision=state.revision+1)
    return ExpiryResult(state=updated,expired=True)

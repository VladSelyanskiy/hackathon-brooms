from __future__ import annotations


import random
import time
from dataclasses import replace
from typing import Iterable


from contracts.contracts import Color, GameState, Point, Turn
from core.game import apply_turn
from core.boundary import validate_boundary



NEIGHBOR8 = tuple((dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dx, dy) != (0, 0))


def _other(color: Color) -> Color:
    return "R" if color == "B" else "B"


def _free_points(state: GameState) -> list[Point]:
    return [Point(x, y) for y, row in enumerate(state.board) for x, c in enumerate(row) if c is None]


def _neighbors(state: GameState, p: Point, color: Color | None = None) -> list[Point]:
    out = []
    n = state.size
    for dx, dy in NEIGHBOR8:
        q = Point(p.x + dx, p.y + dy)
        if 0 <= q.x <= n and 0 <= q.y <= n and (color is None or state.board[q.y][q.x] == color):
            out.append(q)
    return out


def _neighboring_free(state: GameState, source_points: Iterable[Point], radius: int) -> set[Point]:
    free = set(_free_points(state))
    out: set[Point] = set()
    for p in source_points:
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                if max(abs(dx), abs(dy)) > radius:
                    continue
                q = Point(p.x + dx, p.y + dy)
                if q in free:
                    out.add(q)
    return out


def _own_points(state: GameState, color: Color) -> list[Point]:
    return [Point(x, y) for y, row in enumerate(state.board) for x, c in enumerate(row) if c == color]



def _random_level1(state: GameState, color: Color, rng: random.Random) -> Turn:
    free = _free_points(state)
    if not free:
        # On a full board, fall back to an existing legal cycle, if any.
        return _fallback(state, color)
    all_points = [Point(x, y) for y, row in enumerate(state.board) for x, c in enumerate(row) if c is not None]
    nearby = _neighboring_free(state, all_points, 2) if all_points else set(free)
    own_near = _neighboring_free(state, _own_points(state, color), 1)
    candidates = list(nearby or set(free))
    if own_near and rng.random() >= 0.7:
        candidates = list(own_near)
    p = rng.choice(candidates)
    # Only trivial 1x1 squares; randomly close one if legal.
    square_walls = _square_walls_through(state, color, p)
    if square_walls and rng.random() < 0.5:
        wall = rng.choice(square_walls)
        return Turn(place=p, wall=wall)
    return Turn(place=p)


def _square_walls_through(state: GameState, color: Color, p: Point) -> list[tuple[Point, ...]]:
    walls: list[tuple[Point, ...]] = []
    # Four possible unit squares containing p as a corner. Boundary is ordered around square.
    for dx in (-1, 0):
        for dy in (-1, 0):
            x0, y0 = p.x + dx, p.y + dy
            corners = (Point(x0, y0), Point(x0 + 1, y0), Point(x0 + 1, y0 + 1), Point(x0, y0 + 1))
            if p not in corners:
                continue
            if any(not (0 <= q.x <= state.size and 0 <= q.y <= state.size) or
                   (q != p and state.board[q.y][q.x] != color) for q in corners):
                continue
            if validate_boundary(_board_with_place(state, p, color), state.territories, corners).ok:
                # Check game-specific territory restrictions via actual simulation.
                result = apply_turn(state, color, Turn(place=p, wall=corners), 0)
                if result.ok:
                    rotated = corners[corners.index(p):] + corners[:corners.index(p)]
                    walls.append(rotated)
    return walls


def _board_with_place(state: GameState, p: Point, color: Color):
    board = [list(row) for row in state.board]
    board[p.y][p.x] = color
    return board


def _fallback(state: GameState, color: Color) -> Turn:
    free = _free_points(state)
    if free:
        return Turn(place=free[0])
    # Board is full: enumerate already-formed cycles first, then ask core for a fallback.
    cycle_deadline = time.monotonic() + 0.8
    for wall in _existing_cycles(state, color, max_len=24, cap=120, deadline=cycle_deadline):
        candidate = Turn(wall=wall)
        if _apply(state, color, candidate) is not None:
            return candidate
    from core.legal import find_legal_turn
    legal = find_legal_turn(state, color, limit_ms=1200)
    if legal.kind == "found" and legal.turn is not None:
        return legal.turn
    # Contract's precondition normally guarantees at least one move. Defensive final fallback.
    own = _own_points(state, color)
    if len(own) >= 3:
        for i in range(len(own) - 2):
            candidate = tuple(own[i:i + 3])
            if validate_boundary(state.board, state.territories, candidate).ok:
                return Turn(wall=candidate)
    return Turn(place=Point(0, 0))


def _score_diff(state: GameState, color: Color) -> int:
    return state.score2.of(color) - state.score2.of(_other(color))


def _apply(state: GameState, color: Color, turn: Turn) -> GameState | None:
    try:
        sim_state = state if state.turn == color else replace(state, turn=color)
        result = apply_turn(sim_state, color, turn, 0)
    except Exception:
        return None
    return result.state if result.ok else None


def _canonical_wall(wall: tuple[Point, ...]) -> tuple[tuple[int, int], ...]:
    seq = tuple((p.x, p.y) for p in wall)
    rotations = []
    for s in (seq, tuple(reversed(seq))):
        for i in range(len(s)):
            rotations.append(s[i:] + s[:i])
    return min(rotations)


def _turn_key(turn: Turn):
    p = (turn.place.x, turn.place.y) if turn.place else None
    wall = _canonical_wall(turn.wall) if turn.wall else None
    return p, wall


def _candidate_walls_through(state: GameState, color: Color, p: Point, max_path_len: int = 10,
                             path_cap: int = 12, deadline: float | None = None) -> list[tuple[Point, ...]]:
    """Enumerate bounded simple same-color paths between two neighbors of p."""
    board = _board_with_place(state, p, color)
    neighbors = [q for q in _neighbors(state, p, color)]
    walls: list[tuple[Point, ...]] = []
    if len(neighbors) < 2:
        return walls
    adj = {q: _neighbors(state, q, color) for q in _own_points(state, color)}
    # Search paths A..B; resulting cycle starts at P and goes through A..B.
    for i, a in enumerate(neighbors):
        for b in neighbors[i + 1:]:
            found = 0
            path = [a]
            seen = {a}
            def dfs(cur: Point):
                nonlocal found
                if deadline is not None and time.monotonic() >= deadline:
                    return
                if found >= path_cap or len(path) > max_path_len:
                    return
                for nxt in adj.get(cur, ()):
                    if nxt == b and len(path) >= 1:
                        route = tuple(path) + (b,)
                        contour = (p,) + route
                        if len(set(contour)) >= 3 and validate_boundary(board, state.territories, contour).ok:
                            # Full game validation catches own/enemy territory overlap and scoring constraints.
                            tr = Turn(place=p, wall=contour)
                            if apply_turn(state, color, tr, 0).ok:
                                walls.append(contour)
                                found += 1
                        continue
                    if nxt in seen or nxt == b:
                        continue
                    seen.add(nxt); path.append(nxt)
                    dfs(nxt)
                    path.pop(); seen.remove(nxt)
                    if found >= path_cap or (deadline is not None and time.monotonic() >= deadline):
                        return
            dfs(a)
            if deadline is not None and time.monotonic() >= deadline:
                return walls
    return walls



def _existing_cycles(state: GameState, color: Color, max_len: int = 10, cap: int = 20,
                    deadline: float | None = None) -> list[tuple[Point, ...]]:
    points = _own_points(state, color)
    adj = {p: _neighbors(state, p, color) for p in points}
    found: list[tuple[Point, ...]] = []
    seen_cycles = set()
    for start in sorted(points):
        path = [start]
        used = {start}
        def dfs(cur: Point):
            if deadline is not None and time.monotonic() >= deadline:
                return
            if len(path) > max_len or len(found) >= cap:
                return
            for nxt in adj[cur]:
                if nxt == start and len(path) >= 3:
                    contour = tuple(path)
                    key = _canonical_wall(contour)
                    if key not in seen_cycles and validate_boundary(state.board, state.territories, contour).ok:
                        seen_cycles.add(key)
                        found.append(contour)
                    continue
                if nxt in used or nxt < start:
                    continue
                used.add(nxt); path.append(nxt)
                dfs(nxt)
                path.pop(); used.remove(nxt)
                if len(found) >= cap or (deadline is not None and time.monotonic() >= deadline):
                    return
        dfs(start)
        if len(found) >= cap or (deadline is not None and time.monotonic() >= deadline):
            break
    return found


def _capture_moves(state: GameState, color: Color, deadline: float, cap: int = 40):
    moves: list[tuple[int, Turn, GameState]] = []
    seen = set()
    free = _free_points(state)
    # Favor local candidates; for each free point, bounded path enumeration.
    all_points = [Point(x, y) for y, row in enumerate(state.board) for x, c in enumerate(row) if c is not None]
    candidates = list(_neighboring_free(state, all_points, 2)) if all_points else free
    candidates.sort(key=lambda p: (p.y, p.x))
    for p in candidates:
        if time.monotonic() >= deadline:
            break
        for wall in _candidate_walls_through(state, color, p, max_path_len=12, path_cap=5, deadline=deadline):
            turn = Turn(place=p, wall=wall)
            key = _turn_key(turn)
            if key in seen:
                continue
            seen.add(key)
            nxt = _apply(state, color, turn)
            if nxt is not None:
                gain = _score_diff(nxt, color) - _score_diff(state, color)
                moves.append((gain, turn, nxt))
                if len(moves) >= cap:
                    break
        if len(moves) >= cap:
            break
    # Existing contours that can be closed without a new point.
    for wall in _existing_cycles(state, color, max_len=12, cap=20, deadline=deadline):
        turn = Turn(wall=wall)
        key = _turn_key(turn)
        if key in seen:
            continue
        seen.add(key)
        nxt = _apply(state, color, turn)
        if nxt is not None:
            gain = _score_diff(nxt, color) - _score_diff(state, color)
            moves.append((gain, turn, nxt))
        if len(moves) >= cap or time.monotonic() >= deadline:
            break
    moves.sort(key=lambda item: item[0], reverse=True)
    return moves


def _enemy_threats(state: GameState, enemy: Color, deadline: float):
    threats = _capture_moves(state, enemy, deadline, cap=20)
    return threats



def _components_connected_after(state: GameState, color: Color, p: Point) -> int:
    own = set(_own_points(state, color))
    neighbors = [q for q in own if max(abs(q.x - p.x), abs(q.y - p.y)) == 1]
    if not neighbors:
        return 0
    # Count unique components touched by p, approximated by graph components in own point graph.
    comp_ids = {}
    component = 0
    unseen = set(own)
    while unseen:
        seed = next(iter(unseen)); component += 1
        stack = [seed]; unseen.remove(seed)
        while stack:
            cur = stack.pop()
            comp_ids[cur] = component
            for q in _neighbors(state, cur, color):
                if q in unseen:
                    unseen.remove(q); stack.append(q)
    return len({comp_ids[q] for q in neighbors})


def _position_score(state: GameState, color: Color, p: Point) -> float:
    own_neighbors = len(_neighbors(state, p, color))
    enemy_neighbors = len(_neighbors(state, p, _other(color)))
    joined = _components_connected_after(state, color, p)
    center = state.size / 2
    center_distance = abs(p.x - center) + abs(p.y - center)
    # Center is a weak preference; joining separate chains and local density matter more.
    return 5.0 * max(0, joined - 1) + 1.4 * own_neighbors + 0.8 * enemy_neighbors - 0.08 * center_distance



def _gem_setup_score(state: GameState, color: Color, p: Point) -> float:
    if not state.gems:
        return 0.0
    score = 0.0
    own = _own_points(state, color)
    for gem in state.gems:
        # Gem is a cell; use the four corner nodes as the immediate neighborhood.
        corners = (Point(gem.x, gem.y), Point(gem.x + 1, gem.y),
                   Point(gem.x, gem.y + 1), Point(gem.x + 1, gem.y + 1))
        d = min(max(abs(p.x - q.x), abs(p.y - q.y)) for q in corners)
        existing = sum(max(abs(q.x - c.x), abs(q.y - c.y)) <= 1 for q in own for c in corners)
        score += max(0.0, 3.0 - d) * (1.0 + min(existing, 3) * 0.5)
    return score


def _medium(state: GameState, color: Color, budget_ms: int) -> Turn:
    deadline = time.monotonic() + max(20, budget_ms) / 1000.0
    # Reserve time for defense and positional fallback instead of letting capture
    # enumeration consume the entire budget.
    capture_deadline = min(deadline, time.monotonic() + max(20, budget_ms * 0.35) / 1000.0)
    # Immediate capture has highest priority. Score engine evaluates all territory/gem effects.
    captures = _capture_moves(state, color, capture_deadline, cap=30)
    if captures and captures[0][0] > 0:
        best_gain = captures[0][0]
        best = [item for item in captures if item[0] == best_gain]
        return random.choice(best)[1]
    if time.monotonic() >= deadline:
        return _fallback(state, color)

    # Protection: locate opponent's best immediate capture, then try local point blocks.
    enemy = _other(color)
    defense_deadline = min(deadline, time.monotonic() + max(20, budget_ms * 0.30) / 1000.0)
    threats = _enemy_threats(state, enemy, defense_deadline)
    if threats and threats[0][0] > 0:
        threatened_gain = threats[0][0]
        free = _free_points(state)
        # Only evaluate points near the opponent contour/threat nodes, keeping search local.
        threat_points = set()
        for _, turn, _ in threats[:8]:
            if turn.place is not None:
                threat_points.add(turn.place)
            if turn.wall:
                threat_points.update(turn.wall)
        block_candidates = _neighboring_free(state, threat_points, 1)
        block_candidates.update(p for p in free if p in threat_points)
        best_block = None
        best_reduction = 0
        for p in sorted(block_candidates, key=lambda p: (p.y, p.x)):
            if time.monotonic() >= deadline:
                break
            block_state = _apply(state, color, Turn(place=p))
            if block_state is None:
                continue
            after_threats = _enemy_threats(block_state, enemy, defense_deadline)
            after_best = after_threats[0][0] if after_threats else 0
            reduction = threatened_gain - after_best
            if reduction > best_reduction:
                best_reduction, best_block = reduction, p
        if best_block is not None and best_reduction > 0:
            return Turn(place=best_block)

    if time.monotonic() >= deadline:
        return _fallback(state, color)

    # Treasure/gem rings: score candidate points by actual reachable local closure,
    # then by proximity to the gem's four corners and existing friendly points.
    free = _free_points(state)
    gem_candidates = _neighboring_free(state, [Point(g.x, g.y) for g in state.gems], 2)
    gem_candidates.update(_neighboring_free(state, [Point(g.x + 1, g.y + 1) for g in state.gems], 2))
    best_gem = None
    best_gem_score = 0.0
    for p in gem_candidates:
        if time.monotonic() >= deadline:
            break
        score = _gem_setup_score(state, color, p) + _position_score(state, color, p)
        # If placing at p creates any valid closure, prefer the resulting real gain.
        walls = _candidate_walls_through(state, color, p, max_path_len=9, path_cap=3, deadline=deadline)
        for wall in walls:
            after = _apply(state, color, Turn(place=p, wall=wall))
            if after is not None:
                score += max(0, _score_diff(after, color) - _score_diff(state, color)) * 2.0
        if score > best_gem_score:
            best_gem_score, best_gem = score, p
    if best_gem is not None and best_gem_score > 0:
        return Turn(place=best_gem)


    # Positional weighted map. Connections to friendly chains, enemy interference,
    # and center proximity are considered; choose among top ties with mild randomness.
    if free:
        scored = [( _position_score(state, color, p), p) for p in free]
        scored.sort(key=lambda item: item[0], reverse=True)
        top = scored[0][0]
        choices = [p for s, p in scored if s >= top - 0.35]
        return Turn(place=random.choice(choices))
    return _fallback(state, color)




def _prep_moves(state: GameState, color: Color, deadline: float, cap: int = 12):
    """Placements creating immediate captures at a distinct next placement."""
    scored = []
    base = _score_diff(state, color)
    free = _free_points(state)
    # Local candidate region around existing dots, with a board-wide fallback early.
    dots = [Point(x, y) for y, row in enumerate(state.board) for x, c in enumerate(row) if c is not None]
    region = _neighboring_free(state, dots, 2) if dots else set(free)
    for p in sorted(region, key=lambda q: (q.y, q.x)):
        if time.monotonic() >= deadline:
            break
        after_place = _apply(state, color, Turn(place=p))
        if after_place is None:
            continue
        # At the next own turn, simulate a small bounded capture scan.
        second_deadline = min(deadline, time.monotonic() + 0.006)
        captures = _capture_moves(after_place, color, second_deadline, cap=5)
        if captures and captures[0][0] > 0:
            first_gain = captures[0][0]
            # Double threats: two profitable contours with distinct finishing placements.
            # A single ordinary placement cannot block both endpoints.
            second_gain = 0
            first_end = captures[0][1].place
            for item in captures[1:]:
                if item[0] > 0 and item[1].place != first_end:
                    second_gain = item[0]
                    break
            threat_value = first_gain + (1.5 * min(first_gain, second_gain) if second_gain else 0.0)
            scored.append((threat_value + 0.15 * _position_score(state, color, p), Turn(place=p), after_place))
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[:cap]


def _positional_moves(state: GameState, color: Color, cap: int = 12):
    free = _free_points(state)
    ranked = sorted(free, key=lambda p: _position_score(state, color, p), reverse=True)
    return [( _position_score(state, color, p), Turn(place=p), _apply(state, color, Turn(place=p))) for p in ranked[:cap]]


def _unique_ranked_lists(state: GameState, color: Color, deadline: float, root: bool = True):
    """Four heuristic lists; merge with 4/3/2/1 quotas, then fill round-robin."""
    captures = _capture_moves(state, color, deadline, cap=20)
    if time.monotonic() < deadline:
        enemy = _other(color)
        threats = _capture_moves(state, enemy, deadline, cap=12)
    else:
        threats = []
    defenses = []
    if threats:
        target = threats[0][0]
        threat_points = set()
        for _, turn, _ in threats[:6]:
            if turn.place: threat_points.add(turn.place)
            if turn.wall: threat_points.update(turn.wall)
        block_points = _neighboring_free(state, threat_points, 1)
        block_points.update(p for p in _free_points(state) if p in threat_points)
        for p in sorted(block_points, key=lambda q: (q.y, q.x)):
            if time.monotonic() >= deadline: break
            after = _apply(state, color, Turn(place=p))
            if after is None: continue
            small_deadline = min(deadline, time.monotonic()+0.008)
            after_threats = _capture_moves(after, enemy, small_deadline, cap=5)
            remaining = after_threats[0][0] if after_threats else 0
            defenses.append((target-remaining, Turn(place=p), after))
        defenses.sort(key=lambda x: x[0], reverse=True)
    preps = _prep_moves(state, color, min(deadline, time.monotonic()+0.025), cap=8) if time.monotonic()<deadline else []
    positions = _positional_moves(state, color, cap=12)
    # Quota collection and uniqueness.
    lists = [captures, defenses, preps, positions]
    quotas = [4, 3, 2, 1]
    selected=[]; seen=set()
    for items, quota in zip(lists, quotas):
        got=0
        for item in items:
            key=_turn_key(item[1])
            if key in seen: continue
            selected.append(item); seen.add(key); got+=1
            if got>=quota: break
    # Repeated pass: one next unique from each list per round.
    indices=[0]*4
    while len(selected)<10:
        added=False
        for li, items in enumerate(lists):
            while indices[li]<len(items):
                item=items[indices[li]]; indices[li]+=1
                key=_turn_key(item[1])
                if key in seen: continue
                selected.append(item); seen.add(key); added=True; break
            if len(selected)>=10: break
        if not added: break
    if not selected:
        selected=positions[:10]
    return selected


def _evaluate(state: GameState, root_color: Color) -> float:
    score=float(_score_diff(state, root_color))
    if state.result is not None:
        return score * 1000.0
    deadline=time.monotonic()+0.004
    try:
        own=_capture_moves(state, root_color, deadline, cap=2)
        opp=_capture_moves(state, _other(root_color), deadline, cap=2)
        own_gain=max(0,own[0][0]) if own else 0
        opp_gain=max(0,opp[0][0]) if opp else 0
    except Exception:
        own_gain=opp_gain=0
    return score + 0.35*own_gain - 0.35*opp_gain

def _fast_candidates(state: GameState, color: Color, deadline: float, max_count: int = 4):
    out=[]; seen=set()
    captures=_capture_moves(state,color,min(deadline,time.monotonic()+0.012),cap=6)
    for item in captures[:2]:
        key=_turn_key(item[1])
        if key not in seen: out.append(item);seen.add(key)
    if time.monotonic()<deadline:
        positions=_positional_moves(state,color,cap=6)
        for item in positions:
            key=_turn_key(item[1])
            if key not in seen: out.append(item);seen.add(key)
            if len(out)>=max_count:break
    return out[:max_count]

def _minimax(state: GameState, root_color: Color, depth: int, alpha: float, beta: float,
             deadline: float, node_counter: list[int]) -> float:
    node_counter[0]+=1
    if state.result is not None or depth<=0 or time.monotonic()>=deadline:
        return _evaluate(state, root_color)
    moves=_fast_candidates(state,state.turn,min(deadline,time.monotonic()+0.018),max_count=4)
    if not moves: return _evaluate(state, root_color)
    maximizing=state.turn==root_color
    best=-float('inf') if maximizing else float('inf')
    for _, turn, next_state in moves:
        if time.monotonic()>=deadline: break
        if next_state is None: next_state=_apply(state,state.turn,turn)
        if next_state is None: continue
        val=_minimax(next_state,root_color,depth-1,alpha,beta,deadline,node_counter)
        if maximizing:
            best=max(best,val);alpha=max(alpha,best)
        else:
            best=min(best,val);beta=min(beta,best)
        if beta<=alpha:break
    return _evaluate(state,root_color) if best in (-float('inf'),float('inf')) else best

def _hard(state: GameState, color: Color, budget_ms: int) -> Turn:
    start=time.monotonic()
    deadline=start+max(120,budget_ms)/1000.0
    # Keep the Medium tactical recommendation as a safety baseline in the root set.
    baseline=_medium(state,color,budget_ms)
    baseline_state=_apply(state,color,baseline)
    root_moves=_unique_ranked_lists(state,color,min(deadline,start+budget_ms*0.25/1000),root=True)
    if not root_moves:return baseline
    # Add baseline if candidate generation did not already include it.
    seen={_turn_key(item[1]) for item in root_moves}
    if _turn_key(baseline) not in seen:
        root_moves.insert(0,(0,baseline,baseline_state))
    root_moves=root_moves[:8]
    # Evaluate the Medium move first; incomplete searches must not discard the tactical baseline.
    root_moves=[(0,baseline,baseline_state)]+[item for item in root_moves if _turn_key(item[1])!=_turn_key(baseline)]
    best_turn=baseline;best_val=-float('inf');alpha=-float('inf');beta=float('inf');nodes=[0]
    if baseline_state is not None and time.monotonic()<deadline:
        best_val=_minimax(baseline_state,color,2,alpha,beta,deadline,nodes)
    for _,turn,next_state in root_moves[1:]:
        if time.monotonic()>=deadline:break
        if next_state is None:next_state=_apply(state,color,turn)
        if next_state is None:continue
        val=_minimax(next_state,color,2,alpha,beta,deadline,nodes)
        tie=0.02*_position_score(state,color,turn.place) if turn.place else 0
        if val+tie>best_val:best_val=val+tie;best_turn=turn
        alpha=max(alpha,best_val)
    return best_turn

def choose_turn(state: GameState, color: Color, level: str, budget_ms: int = 1000) -> Turn:
    """Choose AI move: easy, medium, or hard (3-ply alpha-beta)."""
    rng = random.Random()
    if level in ("easy", "1", 1, "level1", "casual"):
        return _random_level1(state, color, rng)
    if level in ("medium", "2", 2, "level2", "greedy"):
        return _medium(state, color, budget_ms)
    return _hard(state, color, budget_ms)

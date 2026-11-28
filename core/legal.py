"""Legal move finder with bounded exhaustive cycle search on a full board."""
from __future__ import annotations
import time
from contracts.contracts import Point, Turn, LegalTurn
from .boundary import validate_boundary

def find_legal_turn(state,color,limit_ms=150):
    # Any empty node is a legal placement without a wall.
    for y,row in enumerate(state.board):
        for x,c in enumerate(row):
            if c is None: return LegalTurn(kind='found',turn=Turn(place=Point(x,y)))
    # On a full board, search for a simple cycle in same-color nodes.
    n=state.size+1
    points=[Point(x,y) for y in range(n) for x in range(n) if state.board[y][x]==color]
    deadline=time.monotonic()+max(0,limit_ms)/1000
    adjacency={p:[] for p in points}
    for p in points:
        for q in points:
            if p!=q and max(abs(p.x-q.x),abs(p.y-q.y))==1: adjacency[p].append(q)
    territories=state.territories
    for start in points:
        path=[start]; used={start}
        def dfs(cur):
            if time.monotonic()>deadline: return 'timeout'
            for nxt in adjacency[cur]:
                if nxt==start and len(path)>=3:
                    verdict=validate_boundary(state.board,territories,path)
                    if verdict.ok: return tuple(path)
                if nxt in used or nxt<start: continue
                used.add(nxt); path.append(nxt)
                res=dfs(nxt)
                if res=='timeout' or res: return res
                path.pop(); used.remove(nxt)
            return None
        found=dfs(start)
        if found=='timeout': return LegalTurn(kind='unknown')
        if found: return LegalTurn(kind='found',turn=Turn(wall=found))
    return LegalTurn(kind='none')

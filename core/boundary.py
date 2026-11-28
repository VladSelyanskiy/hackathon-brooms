"""Boundary validation and territory capture geometry."""
from __future__ import annotations
from collections.abc import Sequence
from contracts.contracts import BoundaryResult, Point, Territory
from .geometry import segments_intersect, point_location, masks_for


def neighbors(a: Point,b: Point) -> bool:
    return max(abs(a.x-b.x),abs(a.y-b.y))==1

def has_self_intersection(poly: Sequence[Point]) -> bool:
    n=len(poly)
    if len(set(poly))!=n: return True
    for i in range(n):
        a,b=poly[i],poly[(i+1)%n]
        for j in range(i+1,n):
            if j==i or j==(i+1)%n or (j+1)%n==i: continue
            if segments_intersect(a,b,poly[j],poly[(j+1)%n]): return True
    return False

def same_boundary(a: Sequence[Point],b: Sequence[Point]) -> bool:
    if len(a)!=len(b): return False
    n=len(a)
    for start in range(n):
        if b[start]==a[0]:
            if all(a[i]==b[(start+i)%n] for i in range(n)): return True
            if all(a[i]==b[(start-i)%n] for i in range(n)): return True
    return False

def territory_inside(old: Territory, new_poly: Sequence[Point], size: int) -> bool:
    old_masks=masks_for(old.boundary,size)
    new_masks=masks_for(new_poly,size)
    return bool(old_masks) and all((old_mask & new_masks.get(cell,0))==old_mask for cell,old_mask in old_masks.items())

def territories_overlap(a: Sequence[Point], b: Sequence[Point], size: int) -> bool:
    am,bm=masks_for(a,size),masks_for(b,size)
    return any(mask & bm.get(cell,0) for cell,mask in am.items())

def candidate_inside_old(candidate: Sequence[Point], old: Territory, size: int) -> bool:
    cand_masks=masks_for(candidate,size)
    old_masks=masks_for(old.boundary,size)
    return bool(cand_masks) and all((mask & old_masks.get(cell,0))==mask for cell,mask in cand_masks.items())

def validate_boundary(board, territories, candidate) -> BoundaryResult:
    poly=tuple(candidate)
    n=len(board)-1
    if len(poly)<3:
        return BoundaryResult(ok=False,error="Not neighbors")
    # Required order, and each pass evaluates the entire boundary.
    if any(not neighbors(poly[i],poly[(i+1)%len(poly)]) for i in range(len(poly))):
        return BoundaryResult(ok=False,error="Not neighbors")
    if any(not (0<=p.x<=n and 0<=p.y<=n) or board[p.y][p.x] not in ('B','R') for p in poly):
        return BoundaryResult(ok=False,error="No point")
    colors={board[p.y][p.x] for p in poly}
    if len(colors)!=1: return BoundaryResult(ok=False,error="Different colors")
    if has_self_intersection(poly): return BoundaryResult(ok=False,error="Self-intersection")
    if any(same_boundary(poly,t.boundary) for t in territories): return BoundaryResult(ok=False,error="Duplicate")
    if any(territories_overlap(poly,t.boundary,n) and not territory_inside(t,poly,n) for t in territories): return BoundaryResult(ok=False,error="Inside")
    captured=tuple(i for i,t in enumerate(territories) if territory_inside(t,poly,n))
    return BoundaryResult(ok=True,color=next(iter(colors)),captured_indices0=captured)

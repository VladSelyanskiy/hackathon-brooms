"""Exact grid geometry helpers for Brooms."""
from __future__ import annotations
from typing import Sequence
from contracts.contracts import Point



def orient(a: Point, b: Point, c: Point) -> int:
    return (b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x)

def on_segment(p: Point, a: Point, b: Point) -> bool:
    return orient(a,b,p)==0 and min(a.x,b.x)<=p.x<=max(a.x,b.x) and min(a.y,b.y)<=p.y<=max(a.y,b.y)

def segments_intersect(a: Point,b: Point,c: Point,d: Point) -> bool:
    o1,o2,o3,o4=orient(a,b,c),orient(a,b,d),orient(c,d,a),orient(c,d,b)
    if o1==0 and on_segment(c,a,b): return True
    if o2==0 and on_segment(d,a,b): return True
    if o3==0 and on_segment(a,c,d): return True
    if o4==0 and on_segment(b,c,d): return True
    return (o1>0)!=(o2>0) and (o3>0)!=(o4>0)

def point_location_scaled(px4: int, py4: int, poly: Sequence[Point]) -> int:
    """Location of quarter-grid point. Coordinates are scaled by 4. 0 outside, 1 boundary, 2 inside."""
    inside=False
    n=len(poly)
    for i,a in enumerate(poly):
        b=poly[(i+1)%n]
        ax,ay,bx,by=4*a.x,4*a.y,4*b.x,4*b.y
        cross=(bx-ax)*(py4-ay)-(by-ay)*(px4-ax)
        if cross==0 and min(ax,bx)<=px4<=max(ax,bx) and min(ay,by)<=py4<=max(ay,by): return 1
        if (ay>py4)!=(by>py4):
            # compare intersection x without division, respecting edge direction
            lhs=(px4-ax)*(by-ay)
            rhs=(bx-ax)*(py4-ay)
            if (by-ay)>0:
                if rhs>lhs: inside=not inside
            else:
                if rhs<lhs: inside=not inside
    return 2 if inside else 0

def point_location(p: Point, poly: Sequence[Point]) -> int:
    return point_location_scaled(4*p.x,4*p.y,poly)

def polygon_area2(poly: Sequence[Point]) -> int:
    return abs(sum(poly[i].x*poly[(i+1)%len(poly)].y-poly[(i+1)%len(poly)].x*poly[i].y for i in range(len(poly))))

def cell_mask(poly: Sequence[Point], x: int, y: int) -> int:
    # Bit order: upper-left, upper-right, lower-left, lower-right quarter.
    probes=tuple((dx,dy) for dy in (1,2,3) for dx in (1,2,3))
    mask=0
    for bit,(dx,dy) in enumerate(probes):
        loc=point_location_scaled(4*x+dx,4*y+dy,poly)
        if loc == 2: mask |= 1<<bit
    return mask

def masks_for(poly: Sequence[Point], size: int):
    out={}
    for y in range(size):
        for x in range(size):
            m=cell_mask(poly,x,y)
            if m: out[(x,y)]=m
    return out

def coverage_cells(poly: Sequence[Point], size: int):
    from contracts.contracts import CellCoverage
    result=[]
    for (x,y),mask in masks_for(poly,size).items():
        count=mask.bit_count()
        halves=2 if count>=5 else 1
        result.append(CellCoverage(x,y,halves))
    return tuple(result)

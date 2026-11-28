"""Scoring helpers."""
from contracts.contracts import Score, Territory, cell_score2

def score_territories(territories, gems):
    b=r=0
    for territory in territories:
        for cell in territory.cells:
            value=cell_score2((cell.x,cell.y) in {(p.x,p.y) for p in gems},cell.halves)
            if territory.owner=='B': b+=value
            else: r+=value
    return Score(B=b,R=r)

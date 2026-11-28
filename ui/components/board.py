"""Доска: SVG-рендер состояния и перевод клика в узел сетки.

Правил здесь нет — только рисование по GameState и геометрия клика.
Всё, что связано с легальностью хода, решает core на сервере.
"""

from __future__ import annotations

import base64
import math
from typing import Sequence

from contracts.contracts import Color, GameState, Point

CANVAS = 640
PAD = 44
HIT = 0.46  # доля шага, в пределах которой клик считается попаданием в узел

BG = "#0B0F15"
GRID = "#1A2330"
GRID_EDGE = "#243040"
LABEL = "#3A4759"
BLACK_POINT = "#E9EFF7"
RED_POINT = "#FF5A5A"
BLACK_FILL = "rgba(233,239,247,0.11)"
RED_FILL = "rgba(255,90,90,0.13)"
BLACK_LINE = "rgba(233,239,247,0.62)"
RED_LINE = "rgba(255,90,90,0.66)"
DRAFT = "#2FD46B"
GEM = "#F5C542"


class BoardView:
    """Геометрия доски фиксированного размера."""

    def __init__(self, size: int) -> None:
        self.size = size
        self.step = (CANVAS - 2 * PAD) / size

    # ── геометрия ──────────────────────────────────────────────

    def to_px(self, p: Point) -> tuple[float, float]:
        return PAD + p.x * self.step, PAD + p.y * self.step

    def cell_center(self, x: int, y: int) -> tuple[float, float]:
        return PAD + (x + 0.5) * self.step, PAD + (y + 0.5) * self.step

    def px_to_node(self, px: float, py: float) -> Point | None:
        """Клик → узел. None, если клик мимо всех узлов."""
        gx = round((px - PAD) / self.step)
        gy = round((py - PAD) / self.step)
        if not (0 <= gx <= self.size and 0 <= gy <= self.size):
            return None
        nx, ny = self.to_px(Point(gx, gy))
        if math.hypot(px - nx, py - ny) > self.step * HIT:
            return None
        return Point(gx, gy)

    # ── рендер ─────────────────────────────────────────────────

    def render(
        self,
        state: GameState,
        *,
        draft_place: Point | None = None,
        draft_wall: Sequence[Point] = (),
        interactive: Color | None = None,
        hint_nodes: Sequence[Point] = (),
    ) -> str:
        out: list[str] = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{CANVAS}" height="{CANVAS}" '
            f'viewBox="0 0 {CANVAS} {CANVAS}">',
            f'<rect width="{CANVAS}" height="{CANVAS}" fill="{BG}"/>',
        ]

        # сетка
        for i in range(self.size + 1):
            pos = PAD + i * self.step
            edge = i in (0, self.size)
            stroke = GRID_EDGE if edge else GRID
            out.append(
                f'<line x1="{pos:.1f}" y1="{PAD}" x2="{pos:.1f}" y2="{CANVAS - PAD}" '
                f'stroke="{stroke}" stroke-width="1"/>'
            )
            out.append(
                f'<line x1="{PAD}" y1="{pos:.1f}" x2="{CANVAS - PAD}" y2="{pos:.1f}" '
                f'stroke="{stroke}" stroke-width="1"/>'
            )

        # координаты по краям
        for i in range(self.size + 1):
            pos = PAD + i * self.step
            out.append(
                f'<text x="{pos:.1f}" y="{PAD - 16}" font-family="monospace" font-size="9" '
                f'fill="{LABEL}" text-anchor="middle">{i}</text>'
                f'<text x="{PAD - 16}" y="{pos + 3:.1f}" font-family="monospace" font-size="9" '
                f'fill="{LABEL}" text-anchor="middle">{i}</text>'
            )

        # клады
        for gem in state.gems:
            cx, cy = self.cell_center(gem.x, gem.y)
            s = self.step * 0.16
            out.append(
                f'<path d="M{cx:.1f},{cy - s:.1f} L{cx + s:.1f},{cy:.1f} '
                f'L{cx:.1f},{cy + s:.1f} L{cx - s:.1f},{cy:.1f} Z" '
                f'fill="{GEM}" opacity="0.85"/>'
            )

        # территории
        for t in state.territories:
            if len(t.boundary) < 3:
                continue
            pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in (self.to_px(p) for p in t.boundary))
            fill = BLACK_FILL if t.owner == "B" else RED_FILL
            line = BLACK_LINE if t.owner == "B" else RED_LINE
            out.append(
                f'<polygon points="{pts}" fill="{fill}" stroke="{line}" '
                f'stroke-width="2" stroke-linejoin="round"/>'
            )

        # подсказки допустимых узлов
        for node in hint_nodes:
            cx, cy = self.to_px(node)
            out.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{self.step * 0.17:.1f}" '
                f'fill="none" stroke="{DRAFT}" stroke-width="1.5" opacity="0.55"/>'
            )

        # черновик стены
        if len(draft_wall) > 1:
            pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in (self.to_px(p) for p in draft_wall))
            out.append(
                f'<polyline points="{pts}" fill="none" stroke="{DRAFT}" stroke-width="2.5" '
                f'stroke-dasharray="6 5" stroke-linecap="round" stroke-linejoin="round"/>'
            )
        if draft_wall:
            # замыкающее ребро пунктиром
            a = self.to_px(draft_wall[-1])
            b = self.to_px(draft_wall[0])
            out.append(
                f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" '
                f'stroke="{DRAFT}" stroke-width="1.5" stroke-dasharray="2 6" opacity="0.5"/>'
            )

        # точки
        for y, row in enumerate(state.board):
            for x, color in enumerate(row):
                if color is None:
                    continue
                cx, cy = self.to_px(Point(x, y))
                fill = BLACK_POINT if color == "B" else RED_POINT
                in_wall = Point(x, y) in draft_wall
                r = self.step * (0.135 if in_wall else 0.115)
                ring = DRAFT if in_wall else BG
                out.append(
                    f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" '
                    f'stroke="{ring}" stroke-width="{2.5 if in_wall else 2}"/>'
                )

        # черновик точки
        if draft_place is not None:
            cx, cy = self.to_px(draft_place)
            fill = BLACK_POINT if interactive == "B" else RED_POINT
            out.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{self.step * 0.13:.1f}" '
                f'fill="{fill}" opacity="0.55"/>'
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{self.step * 0.21:.1f}" '
                f'fill="none" stroke="{DRAFT}" stroke-width="1.5" stroke-dasharray="3 4"/>'
            )

        out.append("</svg>")
        return "data:image/svg+xml;base64," + base64.b64encode(
            "".join(out).encode("utf-8")
        ).decode("ascii")

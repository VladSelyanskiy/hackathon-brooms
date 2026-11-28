from __future__ import annotations

import base64
import math
from typing import Callable, List, Optional, Sequence, Tuple
from contracts.contracts import Color, GameState, Point, Territory

CANVAS_SIZE = 600
PADDING = 40


def are_8_neighbors(p1: Point, p2: Point) -> bool:
    return max(abs(p1.x - p2.x), abs(p1.y - p2.y)) == 1


class BoardView:
    """Генератор SVG-представления доски по контракту GameState."""

    def __init__(self, size: int):
        self.size = size
        self.step = (CANVAS_SIZE - 2 * PADDING) / size

    def pt_to_px(self, pt: Point) -> Tuple[float, float]:
        return (PADDING + pt.x * self.step, PADDING + pt.y * self.step)

    def px_to_grid(self, px: float, py: float) -> Optional[Point]:
        gx = round((px - PADDING) / self.step)
        gy = round((py - PADDING) / self.step)
        if 0 <= gx <= self.size and 0 <= gy <= self.size:
            actual_x, actual_y = self.pt_to_px(Point(gx, gy))
            if math.hypot(px - actual_x, py - actual_y) <= self.step * 0.45:
                return Point(gx, gy)
        return None

    def render_svg(
        self,
        state: GameState,
        draft_place: Optional[Point] = None,
        draft_wall: Optional[List[Point]] = None,
        interactive_color: Optional[Color] = None,
    ) -> str:
        draft_wall = draft_wall or []
        elems: List[str] = []

        # 1. Фон
        elems.append(
            f'<rect width="{CANVAS_SIZE}" height="{CANVAS_SIZE}" fill="#f8fafc" rx="10" />'
        )

        # 2. Клады (Часть 5.2) — в клетках (cx, cy)
        for gem in state.gems:
            gx = PADDING + gem.x * self.step
            gy = PADDING + gem.y * self.step
            elems.append(
                f'<rect x="{gx}" y="{gy}" width="{self.step}" height="{self.step}" '
                f'fill="#fef08a" opacity="0.65" stroke="#eab308" stroke-width="1.5" stroke-dasharray="3,3" />'
            )
            elems.append(
                f'<text x="{gx + self.step/2}" y="{gy + self.step/2 + 6}" font-size="18" text-anchor="middle">👑</text>'
            )

        # 3. Линии сетки и координаты
        for i in range(self.size + 1):
            pos = PADDING + i * self.step
            # Координаты (0..size)
            elems.append(
                f'<text x="{pos}" y="{PADDING - 14}" font-size="11" font-weight="600" fill="#64748b" text-anchor="middle">{i}</text>'
            )
            elems.append(
                f'<text x="{PADDING - 14}" y="{pos + 4}" font-size="11" font-weight="600" fill="#64748b" text-anchor="middle">{i}</text>'
            )
            # Вертикальные и горизонтальные линии
            elems.append(
                f'<line x1="{pos}" y1="{PADDING}" x2="{pos}" y2="{CANVAS_SIZE - PADDING}" stroke="#cbd5e1" stroke-width="1.2" />'
            )
            elems.append(
                f'<line x1="{PADDING}" y1="{pos}" x2="{CANVAS_SIZE - PADDING}" y2="{pos}" stroke="#cbd5e1" stroke-width="1.2" />'
            )

        # 4. Захваченные территории (Territory)
        for t in state.territories:
            pts_coords = [self.pt_to_px(p) for p in t.boundary]
            pts_str = " ".join([f"{x:.1f},{y:.1f}" for x, y in pts_coords])
            fill_color = "rgba(15, 23, 42, 0.22)" if t.owner == "B" else "rgba(239, 68, 68, 0.22)"
            stroke_color = "#0f172a" if t.owner == "B" else "#dc2626"
            elems.append(
                f'<polygon points="{pts_str}" fill="{fill_color}" stroke="{stroke_color}" stroke-width="3.5" stroke-linejoin="round" />'
            )

        # 5. Активный черновик стены (draft_wall)
        if len(draft_wall) > 1:
            poly_coords = [self.pt_to_px(p) for p in draft_wall]
            poly_str = " ".join([f"{x:.1f},{y:.1f}" for x, y in poly_coords])
            elems.append(
                f'<polyline points="{poly_str}" fill="none" stroke="#2563eb" stroke-width="3" stroke-dasharray="5,5" stroke-linecap="round" />'
            )

        # 6. Подсветка допустимых следующих точек для черновика стены
        if draft_wall and interactive_color:
            last = draft_wall[-1]
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx, ny = last.x + dx, last.y + dy
                    if 0 <= nx <= self.size and 0 <= ny <= self.size:
                        np = Point(nx, ny)
                        # Замыкание в начало?
                        can_close = (np == draft_wall[0] and len(draft_wall) >= 3)
                        # Добавление новой точки своего цвета?
                        # точка своего цвета может быть из board или draft_place
                        is_own = False
                        if 0 <= ny < len(state.board) and 0 <= nx < len(state.board[ny]):
                            if state.board[ny][nx] == interactive_color:
                                is_own = True
                        if draft_place and np == draft_place:
                            is_own = True

                        if can_close:
                            cx, cy = self.pt_to_px(np)
                            elems.append(
                                f'<circle cx="{cx}" cy="{cy}" r="12" fill="none" stroke="#16a34a" stroke-width="2.5" opacity="0.9" stroke-dasharray="3,3" />'
                            )
                        elif is_own and np not in draft_wall:
                            cx, cy = self.pt_to_px(np)
                            elems.append(
                                f'<circle cx="{cx}" cy="{cy}" r="10" fill="none" stroke="#3b82f6" stroke-width="2" opacity="0.75" />'
                            )

        # 7. Точки на доске (state.board[y][x])
        for y, row in enumerate(state.board):
            for x, cell_color in enumerate(row):
                if cell_color is not None:
                    p = Point(x, y)
                    cx, cy = self.pt_to_px(p)
                    fill = "#0f172a" if cell_color == "B" else "#dc2626"
                    in_wall = p in draft_wall
                    r = 8 if in_wall else 6.5
                    stroke = "#38bdf8" if in_wall else "#ffffff"
                    swidth = 2.5 if in_wall else 1.5
                    elems.append(
                        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{swidth}" />'
                    )

        # 8. Черновик новой точки (draft_place)
        if draft_place is not None:
            cx, cy = self.pt_to_px(draft_place)
            fill = "#0f172a" if interactive_color == "B" else "#dc2626"
            elems.append(
                f'<circle cx="{cx}" cy="{cy}" r="7.5" fill="{fill}" stroke="#fbbf24" stroke-width="3" />'
            )
            elems.append(
                f'<circle cx="{cx}" cy="{cy}" r="13" fill="none" stroke="#fbbf24" stroke-width="2" opacity="0.8" stroke-dasharray="3,3" />'
            )

        svg_content = f'<svg xmlns="http://www.w3.org/2000/svg" width="{CANVAS_SIZE}" height="{CANVAS_SIZE}" viewBox="0 0 {CANVAS_SIZE} {CANVAS_SIZE}">{"".join(elems)}</svg>'
        return "data:image/svg+xml;base64," + base64.b64encode(svg_content.encode("utf-8")).decode("utf-8")

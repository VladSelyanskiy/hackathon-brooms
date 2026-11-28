import pygame
import sys
from collections import deque

# ----------------------------- КОНСТАНТЫ ------------------------------------
WIDTH, HEIGHT = 900, 760
MAIN_STEP = 30
FPS = 30

WHITE = pygame.Color("#E8E2E2")
BLACK = pygame.Color("#111111")
RED   = pygame.Color("#E23939")
GRAY  = pygame.Color("#8C8C8C")
DARK  = pygame.Color("#333333")
GREEN = pygame.Color("#2E9E4F")
BLUE  = pygame.Color("#2E5F9E")
LIGHT = pygame.Color("#F5F0F0")

NODE_RADIUS = 5
CLICK_RADIUS = 12

# --------------------------- ИГРОВОЕ СОСТОЯНИЕ ------------------------------
N = 10                     # размер поля (4..20), меняется в меню
FIELD_LEFT = 60
FIELD_TOP = 90
FIELD_SIZE = N * MAIN_STEP
FIELD_RIGHT = FIELD_LEFT + FIELD_SIZE
FIELD_BOTTOM = FIELD_TOP + FIELD_SIZE

# владелец узла: None / 'R' / 'B'
owner = [[None] * (N + 1) for _ in range(N + 1)]
# временно выбранные узлы текущим игроком (ещё не зафиксированы)
pending = set()
# захваченные территории: список dict {color, cells(set), border(set)}
territories = []

current_player = 'R'
game_over = False
message = ""
winner_text = ""

pygame.init()
window_surface = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Захват территорий")
clock = pygame.time.Clock()
font       = pygame.font.SysFont('Verdana', 15)
font_small = pygame.font.SysFont('Verdana', 13)
font_big   = pygame.font.SysFont('Verdana', 22, bold=True)

# ------------------------------- УТИЛИТЫ ------------------------------------
def node_center(row, col):
    return (FIELD_LEFT + col * MAIN_STEP,
            FIELD_TOP + row * MAIN_STEP)

def find_node_at(pos):
    mx, my = pos
    if not (FIELD_LEFT - CLICK_RADIUS <= mx <= FIELD_RIGHT + CLICK_RADIUS and
            FIELD_TOP - CLICK_RADIUS <= my <= FIELD_BOTTOM + CLICK_RADIUS):
        return None
    col = round((mx - FIELD_LEFT) / MAIN_STEP)
    row = round((my - FIELD_TOP) / MAIN_STEP)
    if 0 <= row <= N and 0 <= col <= N:
        cx, cy = node_center(row, col)
        if (mx - cx) ** 2 + (my - cy) ** 2 <= CLICK_RADIUS ** 2:
            return row, col
    return None

def reset_game(n):
    global N, FIELD_SIZE, FIELD_RIGHT, FIELD_BOTTOM
    global owner, pending, territories, current_player, game_over, message, winner_text
    N = n
    FIELD_SIZE = N * MAIN_STEP
    FIELD_RIGHT = FIELD_LEFT + FIELD_SIZE
    FIELD_BOTTOM = FIELD_TOP + FIELD_SIZE
    owner = [[None] * (N + 1) for _ in range(N + 1)]
    pending = set()
    territories = []
    current_player = 'R'
    game_over = False
    message = "Ход красных"
    winner_text = ""

# -------------------- ГЕОМЕТРИЯ И ПРОВЕРКИ (по заданию) ---------------------

def chebyshev(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))

def check_neighbors(border):
    n = len(border)
    for i in range(n):
        if chebyshev(border[i], border[(i + 1) % n]) != 1:
            return False
    return True

def check_points_exist(border):
    # Точка существует, если в ней уже стоит цветная точка (владелец)
    for (x, y) in border:
        if not (0 <= x <= N and 0 <= y <= N):
            return False
        if owner[y][x] is None:
            return False
    return True

def check_colors(border):
    colors = {owner[y][x] for (x, y) in border}
    colors.discard(None)
    return len(colors) <= 1

def segments_intersect(p1, p2, p3, p4):
    """Пересечение отрезков (включая касание в концах — обрабатываем отдельно)."""
    def orient(a, b, c):
        v = (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
        return 0 if v == 0 else (1 if v > 0 else -1)
    def on_seg(a, b, c):
        return (min(a[0], b[0]) <= c[0] <= max(a[0], b[0]) and
                min(a[1], b[1]) <= c[1] <= max(a[1], b[1]))
    o1 = orient(p1, p2, p3)
    o2 = orient(p1, p2, p4)
    o3 = orient(p3, p4, p1)
    o4 = orient(p3, p4, p2)
    if o1 != o2 and o3 != o4:
        return True
    if o1 == 0 and on_seg(p1, p2, p3): return True
    if o2 == 0 and on_seg(p1, p2, p4): return True
    if o3 == 0 and on_seg(p3, p4, p1): return True
    if o4 == 0 and on_seg(p3, p4, p2): return True
    return False

def check_self_intersection(border):
    n = len(border)
    # дубликаты
    if len(set(border)) != n:
        return False
    # самопересечения несмежных рёбер
    for i in range(n):
        a1, a2 = border[i], border[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i or (j + 1) % n == i or j == (i + 1) % n:
                continue
            b1, b2 = border[j], border[(j + 1) % n]
            if segments_intersect(a1, a2, b1, b2):
                # пересечение в общей вершине допустимо, если это конец
                common = {a1, a2} & {b1, b2}
                if common:
                    # касание в точке, но не «наложение» — считаем нормальным
                    continue
                return False
    return True

def poly_area(border):
    s = 0
    n = len(border)
    for i in range(n):
        x1, y1 = border[i]
        x2, y2 = border[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0

def point_in_polygon(px, py, poly):
    """Ray casting. poly — список (x,y)."""
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and \
           (px < (xj - xi) * (py - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside

def point_on_polygon(px, py, poly):
    n = len(poly)
    for i in range(n):
        a = poly[i]; b = poly[(i + 1) % n]
        # на отрезке?
        if min(a[0], b[0]) <= px <= max(a[0], b[0]) and \
           min(a[1], b[1]) <= py <= max(a[1], b[1]):
            if (b[0]-a[0])*(py-a[1]) == (b[1]-a[1])*(px-a[0]):
                return True
    return False

def same_border_cyclic(b1, b2):
    """Совпадают ли границы с точностью до сдвига и направления."""
    if len(b1) != len(b2):
        return False
    n = len(b1)
    s2 = set(b2)
    if set(b1) != s2:
        return False
    for shift in range(n):
        if all(b1[(i + shift) % n] == b2[i] for i in range(n)):
            return True
        if all(b1[(shift - i) % n] == b2[i] for i in range(n)):
            return True
    return False

def border_inside_other(border, other_border):
    """Хотя бы одна точка border строго внутри other_border."""
    for (x, y) in border:
        if point_in_polygon(x, y, other_border):
            return True
    return False

def validate_new_border(border):
    """Возвращает (ok: bool, err: str). Порядок ошибок как в задании."""
    if not check_neighbors(border):
        return False, "Not neighbors"
    if not check_points_exist(border):
        return False, "No point"
    if not check_colors(border):
        return False, "Different colors"
    if not check_self_intersection(border):
        return False, "Self-intersection"
    # Duplicate
    for t in territories:
        if same_border_cyclic(border, t['border']):
            return False, "Duplicate"
    # Inside: новая граница (или часть) строго внутри другой границы
    for t in territories:
        if border_inside_other(border, t['border']):
            return False, "Inside"
    return True, ""

def cells_inside(border):
    """Клетки поля (x,y)-(x+1,y+1), центр которых внутри полигона."""
    res = set()
    for y in range(N):
        for x in range(N):
            cx, cy = x + 0.5, y + 0.5
            if point_in_polygon(cx, cy, border) or point_on_polygon(cx, cy, border):
                res.add((x, y))
    return res

# ---------------------- ИГРОВАЯ ЛОГИКА --------------------------------------

def try_capture(player):
    """Пытается захватить территорию из зафиксированных точек цвета player.
    Возвращает сообщение."""
    global territories, owner, message
    color = player
    # Точки текущего цвета — кандидаты
    pts = [(x, y) for y in range(N + 1) for x in range(N + 1) if owner[y][x] == color]
    if len(pts) < 3:
        return "Слишком мало точек для территории"
    # Пробуем взять все точки как границу в порядке обхода (сортировка по углу от центра)
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    import math
    border = sorted(pts, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
    ok, err = validate_new_border(border)
    if not ok:
        return f"Территория не создана: {err}"
    cells = cells_inside(border)
    if not cells:
        return "Внутри пусто — территория не создана"
    # Захват: территории противника, целиком лежащие внутри -> переходят нам
    new_color = color
    for t in territories:
        if t['color'] != color and t['cells'] and t['cells'].issubset(cells):
            t['color'] = color
            for (x, y) in t['border']:
                owner[y][x] = color
    # Добавляем новую территорию
    territories.append({'color': color, 'cells': cells, 'border': border})
    for (x, y) in border:
        owner[y][x] = color
    return f"Захвачено клеток: {len(cells)}"

def all_nodes_filled():
    for y in range(N + 1):
        for x in range(N + 1):
            if owner[y][x] is None:
                return False
    return True

def count_territories(color):
    return sum(1 for t in territories if t['color'] == color)

def count_cells(color):
    return sum(len(t['cells']) for t in territories if t['color'] == color)

def finish_game():
    global game_over, winner_text
    game_over = True
    rc = count_territories('R'); bc = count_territories('B')
    rcell = count_cells('R'); bcell = count_cells('B')
    if rc > bc: winner_text = f"Победили КРАСНЫЕ ({rc}:{bc})"
    elif bc > rc: winner_text = f"Победили ЧЁРНЫЕ ({bc}:{rc})"
    else:
        if rcell > bcell: winner_text = f"Победили КРАСНЫЕ по клеткам ({rcell}:{bcell})"
        elif bcell > rcell: winner_text = f"Победили ЧЁРНЫЕ по клеткам ({bcell}:{rcell})"
        else: winner_text = "НИЧЬЯ"

# ------------------------------ UI ------------------------------------------
button_start   = pygame.Rect(60, 15, 130, 30)
button_commit  = pygame.Rect(210, 15, 150, 30)
button_finish  = pygame.Rect(380, 15, 150, 30)
button_newgame = pygame.Rect(550, 15, 150, 30)

size_minus = pygame.Rect(730, 15, 30, 30)
size_plus  = pygame.Rect(800, 15, 30, 30)

running = True
menu_open = False
menu_sizes = [4, 6, 8, 10, 12, 15, 20]
menu_rects = []

reset_game(10)
menu_open = True  # старт с выбором размера

def draw_text(surf, text, x, y, f=font, color=DARK):
    surf.blit(f.render(text, True, color), (x, y))

while running:
    clock.tick(FPS)
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos

            if menu_open:
                for i, (r, sz) in enumerate(menu_rects):
                    if r.collidepoint(pos):
                        reset_game(sz)
                        menu_open = False
                        break
                continue

            if button_start.collidepoint(pos):
                reset_game(N)
            elif button_commit.collidepoint(pos) and not game_over:
                # фиксируем точки pending
                if not pending:
                    message = "Нет выбранных точек"
                else:
                    for (r, c) in pending:
                        owner[r][c] = current_player
                    msg = try_capture(current_player)
                    pending.clear()
                    if all_nodes_filled():
                        finish_game()
                    else:
                        current_player = 'B' if current_player == 'R' else 'R'
                    message = msg
            elif button_finish.collidepoint(pos) and not game_over:
                finish_game()
            elif button_newgame.collidepoint(pos):
                menu_open = True
                menu_sizes = [4, 6, 8, 10, 12, 15, 20]
            elif not game_over:
                node = find_node_at(pos)
                if node is not None:
                    r, c = node
                    # можно ставить только на свободный узел
                    if (r, c) in pending:
                        pending.discard((r, c))
                    elif owner[r][c] is None:
                        pending.add((r, c))

    # --------------------------- РЕНДЕР -------------------------------------
    window_surface.fill(WHITE)

    # Кнопки
    for rect, label in [(button_start, "Начать заново"),
                        (button_commit, "Сделать ход"),
                        (button_finish, "Завершить игру"),
                        (button_newgame, "Выбрать размер")]:
        pygame.draw.rect(window_surface, GRAY, rect, border_radius=6)
        t = font_small.render(label, True, BLACK)
        window_surface.blit(t, t.get_rect(center=rect.center))

    # Подписи поля
    draw_text(window_surface, f"Размер поля: {N}", 730, 55, font_small)
    draw_text(window_surface, "Ход: " + ("КРАСНЫЕ" if current_player == 'R' else "ЧЁРНЫЕ"),
              60, 55, font, RED if current_player == 'R' else BLACK)
    draw_text(window_surface, message, 210, 55, font_small, DARK)
    draw_text(window_surface, f"Территории: R={count_territories('R')}  B={count_territories('B')}",
              500, 55, font_small, DARK)

    # Сетка
    for i in range(N + 1):
        x = FIELD_LEFT + i * MAIN_STEP
        y = FIELD_TOP + i * MAIN_STEP
        pygame.draw.line(window_surface, GRAY, (x, FIELD_TOP), (x, FIELD_BOTTOM), 1)
        pygame.draw.line(window_surface, GRAY, (FIELD_LEFT, y), (FIELD_RIGHT, y), 1)

    # Заливка территорий
    for t in territories:
        col = pygame.Color("#F5B7B7") if t['color'] == 'R' else pygame.Color("#B7B7D0")
        for (x, y) in t['cells']:
            rect = pygame.Rect(FIELD_LEFT + x * MAIN_STEP, FIELD_TOP + y * MAIN_STEP,
                               MAIN_STEP, MAIN_STEP)
            pygame.draw.rect(window_surface, col, rect)

    # Границы территорий
    for t in territories:
        pts = [node_center(y, x) for (x, y) in t['border']]
        if len(pts) >= 3:
            pygame.draw.polygon(window_surface, RED if t['color'] == 'R' else BLACK, pts, 2)

    # Точки-владельцы
    for y in range(N + 1):
        for x in range(N + 1):
            col = owner[y][x]
            if col == 'R':
                pygame.draw.circle(window_surface, RED, node_center(y, x), NODE_RADIUS)
            elif col == 'B':
                pygame.draw.circle(window_surface, BLACK, node_center(y, x), NODE_RADIUS)
            else:
                pygame.draw.circle(window_surface, GRAY, node_center(y, x), 3)

    # Pending-точки текущего игрока
    for (r, c) in pending:
        col = RED if current_player == 'R' else BLACK
        pygame.draw.circle(window_surface, col, node_center(r, c), NODE_RADIUS + 2)

    # Финальный текст
    if game_over:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 60))
        window_surface.blit(overlay, (0, 0))
        t = font_big.render(winner_text, True, pygame.Color("#FFF8DC"))
        window_surface.blit(t, t.get_rect(center=(WIDTH // 2, HEIGHT // 2)))

    # Меню выбора размера
    if menu_open:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 150))
        window_surface.blit(overlay, (0, 0))
        title = font_big.render("Выберите размер поля", True, pygame.Color("#FFFFFF"))
        window_surface.blit(title, title.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 120)))
        menu_rects = []
        bw, bh = 150, 40
        total = len(menu_sizes)
        cols = 4
        for idx, sz in enumerate(menu_sizes):
            row = idx // cols; col = idx % cols
            x = WIDTH // 2 - (cols * (bw + 10)) // 2 + col * (bw + 10)
            y = HEIGHT // 2 - 40 + row * (bh + 10)
            r = pygame.Rect(x, y, bw, bh)
            menu_rects.append((r, sz))
            pygame.draw.rect(window_surface, LIGHT, r, border_radius=8)
            t = font.render(f"{sz} x {sz}", True, DARK)
            window_surface.blit(t, t.get_rect(center=r.center))

    pygame.display.update()

pygame.quit()
sys.exit()
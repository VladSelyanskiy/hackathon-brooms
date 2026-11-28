import pygame
import random

WIDTH = 720
HEIGHT = 720
MAIN_STEP = 30
FPS = 10

WHITE = pygame.Color("#E0D9D9")
BLACK = pygame.Color("#000000")
RED = pygame.Color("#E23939")
GRAY = pygame.Color("#999999")

N = 20
FIELD_LEFT = 60
FIELD_TOP = 60
FIELD_SIZE = N * MAIN_STEP
FIELD_RIGHT = FIELD_LEFT + FIELD_SIZE
FIELD_BOTTOM = FIELD_TOP + FIELD_SIZE

NODE_RADIUS = 5 # радиус триггерной точки
CLICK_RADIUS = 12 # радиус попадания клика по узлу

pygame.init()
window_surface = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("My Game")
clock = pygame.time.Clock()

button_font = pygame.font.SysFont('Verdana', 15)
button_color = GRAY
button_rect = pygame.Rect(310, 10, 100, 30)
button_text = button_font.render('Начать игру', True, BLACK)

node_states = [[0] * (N + 1) for _ in range(N + 1)]


def node_center(row, col):
    """Координаты центра узла (row, col) на экране."""
    return (FIELD_LEFT + col * MAIN_STEP,
            FIELD_TOP + row * MAIN_STEP)


def find_node_at(pos):
    """Возвращает (row, col) ближайшего узла, если клик попал в радиус, иначе None."""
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

running = True
while running:
    clock.tick(FPS)

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            # сначала проверяем кнопку
            if button_rect.collidepoint(event.pos):
                print("Действие!")
            else:
                node = find_node_at(event.pos)
                if node is not None:
                    r, c = node
                    node_states[r][c] ^= 1   # переключаем 0 <-> 1
                    print(f"Узел ({r}, {c}) -> {node_states[r][c]}")

    window_surface.fill(WHITE)

    pygame.draw.rect(window_surface, button_color, button_rect)
    button_rect_center = button_text.get_rect(center=button_rect.center)
    window_surface.blit(button_text, button_rect_center)

    for i in range(N + 1):
        x = FIELD_LEFT + i * MAIN_STEP
        y = FIELD_TOP + i * MAIN_STEP
        pygame.draw.line(window_surface, GRAY, (x, FIELD_TOP), (x, FIELD_BOTTOM), 2)
        pygame.draw.line(window_surface, GRAY, (FIELD_LEFT, y), (FIELD_RIGHT, y), 2)

    for row in range(N + 1):
        for col in range(N + 1):
            color = RED if node_states[row][col] else GRAY
            pygame.draw.circle(window_surface, color, node_center(row, col), NODE_RADIUS)

    pygame.display.update()

pygame.quit()
import pygame
from sync_modes import MODE_RACE, MODE_MUTEX, MODE_SEMAPHORE, MODE_MONITOR, MODE_DEADLOCK

def _wrap_text(text: str, font, max_width: int):
    words = text.split()
    lines, current = [], ""
    for w in words:
        test = (current + " " + w).strip()
        if font.size(test)[0] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = w
    if current:
        lines.append(current)
    return lines

def get_mode_description(mode: int) -> str:
    if mode == MODE_RACE:
        return "Modo 1 (Race): 2 hilos pueden ser atendidos a la vez SIN lock -> acceso simultáneo al recurso compartido."
    if mode == MODE_MUTEX:
        return "Modo 2 (Mutex): solo 1 hilo entra a recepción; los demás esperan el lock (exclusión mutua)."
    if mode == MODE_SEMAPHORE:
        return "Modo 3 (Semáforo): elevador cupo=2. Solo 2 lo usan simultáneamente; luego pasan a recepción."
    if mode == MODE_MONITOR:
        return "Modo 4 (Monitor): caja fuerte con lock interno; acceso protegido automáticamente."
    if mode == MODE_DEADLOCK:
        return ("Modo 5 (Deadlock): 2 hilos toman LLAVE/TOALLA en orden opuesto y quedan esperando R2. "
                "ENCARGADO (E) simula preempción (intervención externa) para romper el deadlock.")
    return "Modo desconocido."

def draw_hotel_layout(screen, recep_rect: pygame.Rect, mode: int, font):
    screen.fill((20, 22, 28))
    pygame.draw.rect(screen, (35, 38, 46), pygame.Rect(40, 60, 920, 540), border_radius=16)

    # Recepción
    pygame.draw.rect(screen, (60, 90, 140), recep_rect, border_radius=12)
    txt = font.render("RECEPCIÓN (Sección crítica)", True, (230, 230, 230))
    screen.blit(txt, (recep_rect.centerx - txt.get_width() // 2, recep_rect.y + 10))

    if mode == MODE_SEMAPHORE:
        elev = pygame.Rect(120, 120, 210, 90)
        pygame.draw.rect(screen, (110, 80, 160), elev, border_radius=12)
        t = font.render("ELEVADORES (cupo=2)", True, (230, 230, 230))
        screen.blit(t, (elev.centerx - t.get_width() // 2, elev.centery - 10))

    if mode == MODE_MONITOR:
        safe = pygame.Rect(700, 120, 240, 90)
        pygame.draw.rect(screen, (80, 140, 100), safe, border_radius=12)
        t = font.render("CAJA FUERTE (Monitor)", True, (230, 230, 230))
        screen.blit(t, (safe.centerx - t.get_width() // 2, safe.centery - 10))

    if mode == MODE_DEADLOCK:
        a = pygame.Rect(120, 120, 210, 90)
        b = pygame.Rect(700, 120, 240, 90)
        pygame.draw.rect(screen, (150, 120, 60), a, border_radius=12)
        pygame.draw.rect(screen, (150, 120, 60), b, border_radius=12)
        t1 = font.render("LLAVE", True, (20, 20, 20))
        t2 = font.render("TOALLA", True, (20, 20, 20))
        screen.blit(t1, (a.centerx - t1.get_width() // 2, a.centery - 10))
        screen.blit(t2, (b.centerx - t2.get_width() // 2, b.centery - 10))

def draw_hud(screen, mode_id: int, mode_label: str, registro_count: int, running: bool,
             elev_in_use: int, elev_cap: int, safe_saldo: int, font):
    hud = pygame.Surface((920, 40), pygame.SRCALPHA)
    hud.fill((0, 0, 0, 130))
    screen.blit(hud, (40, 10))

    left = font.render(f"Modo: {mode_id} - {mode_label}", True, (255, 255, 255))
    mid = font.render(f"Registro: {registro_count} | Elevadores: {elev_in_use}/{elev_cap} | Caja: {safe_saldo}",
                      True, (255, 255, 255))
    right = font.render(("RUN" if running else "PAUSE") + " | 1-5 modos, SPACE pausa, R reset",
                        True, (255, 255, 255))

    screen.blit(left, (55, 20))
    screen.blit(mid, (40 + 920 // 2 - mid.get_width() // 2, 20))
    screen.blit(right, (40 + 920 - right.get_width() - 10, 20))

def draw_description_box(screen, mode: int, blackout: bool, font):
    box = pygame.Rect(40, 560, 660, 90)
    surf = pygame.Surface((box.w, box.h), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 150))
    screen.blit(surf, (box.x, box.y))

    title = "Descripción"
    if blackout:
        title = "Descripción (APAGÓN: simulación pausada)"
    title_txt = font.render(title, True, (255, 255, 255))
    screen.blit(title_txt, (box.x + 10, box.y + 8))

    desc = get_mode_description(mode)
    lines = _wrap_text(desc, font, box.w - 20)
    y = box.y + 30
    for ln in lines[:3]:
        t = font.render(ln, True, (230, 230, 230))
        screen.blit(t, (box.x + 10, y))
        y += 20

def draw_button(screen, rect: pygame.Rect, label: str, font, active: bool):
    color = (180, 60, 60) if not active else (60, 180, 90)
    pygame.draw.rect(screen, color, rect, border_radius=10)
    pygame.draw.rect(screen, (0, 0, 0), rect, width=2, border_radius=10)
    txt = font.render(label, True, (20, 20, 20))
    screen.blit(txt, (rect.centerx - txt.get_width() // 2, rect.centery - txt.get_height() // 2))

def draw_blackout_overlay(screen):
    overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 140))
    screen.blit(overlay, (0, 0))
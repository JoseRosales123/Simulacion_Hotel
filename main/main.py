import random
import pygame
import threading  # requisito del curso

from entities import Guest, RectZone
from sync_modes import (
    MODE_RACE, MODE_MUTEX, MODE_SEMAPHORE, MODE_MONITOR, MODE_DEADLOCK,
    setup_mode_objects, mode_name
)
from ui import (
    draw_hotel_layout, draw_hud, draw_description_box,
    draw_button, draw_blackout_overlay
)

W, H = 1000, 650
NUM_THREADS = 8

QUEUE_LAYOUT = {
    "recep": {"base": (420, 340), "dx": 0, "dy": 34},
    "elev":  {"base": (160, 240), "dx": 0, "dy": 34},
    "safe":  {"base": (780, 240), "dx": 0, "dy": 34},
    "dead":  {"base": (420, 360), "dx": 0, "dy": 34},
}

queue_lock = threading.Lock()
queue_orders = {name: [] for name in QUEUE_LAYOUT.keys()}

id_lock = threading.Lock()
next_guest_id = NUM_THREADS + 1

elev_lock = threading.Lock()
elev_in_use = 0
ELEV_CAP = 2

intervention_lock = threading.Lock()
intervention_requested = False
last_intervention_time = 0.0


def main():
    global next_guest_id, elev_in_use, intervention_requested, last_intervention_time

    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Simulación Hotel - Concurrencia y Sincronización")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("Arial", 16)
    big_font = pygame.font.SysFont("Arial", 26, bold=True)

    recep_zone = RectZone(390, 170, 220, 130)
    elev_zone = RectZone(120, 120, 210, 90)
    safe_zone = RectZone(700, 120, 240, 90)

    key_zone = RectZone(120, 120, 210, 90)
    towel_zone = RectZone(700, 120, 240, 90)

    recep_rect = pygame.Rect(recep_zone.x, recep_zone.y, recep_zone.w, recep_zone.h)

    registro_count = 0
    running_sim = True
    current_mode = MODE_RACE

    blackout = False
    blackout_btn = pygame.Rect(740, 582, 220, 56)
    encargado_btn = pygame.Rect(740, 515, 220, 56)

    guests = []
    objs = {}

    def shared_get():
        return registro_count

    def shared_set(v):
        nonlocal registro_count
        registro_count = v

    def get_next_id():
        global next_guest_id
        with id_lock:
            val = next_guest_id
            next_guest_id += 1
            return val

    def elev_enter():
        global elev_in_use
        with elev_lock:
            elev_in_use += 1

    def elev_exit():
        global elev_in_use
        with elev_lock:
            elev_in_use = max(0, elev_in_use - 1)

    def get_elev_in_use():
        with elev_lock:
            return elev_in_use

    # queues
    def reset_queues():
        with queue_lock:
            for k in queue_orders:
                queue_orders[k] = []

    def ensure_in_queue(queue_name, slot_id):
        with queue_lock:
            if slot_id not in queue_orders[queue_name]:
                queue_orders[queue_name].append(slot_id)

    def remove_slot(queue_name, slot_id):
        with queue_lock:
            if slot_id in queue_orders[queue_name]:
                queue_orders[queue_name].remove(slot_id)

    def dequeue_front(queue_name):
        with queue_lock:
            if queue_orders[queue_name]:
                queue_orders[queue_name].pop(0)

    def enqueue_back(queue_name, slot_id):
        with queue_lock:
            if slot_id in queue_orders[queue_name]:
                queue_orders[queue_name].remove(slot_id)
            queue_orders[queue_name].append(slot_id)

    def get_queue_index(queue_name, slot_id) -> int:
        ensure_in_queue(queue_name, slot_id)
        with queue_lock:
            return queue_orders[queue_name].index(slot_id)

    def get_queue_spot(queue_name, slot_id, just_index=False):
        idx = get_queue_index(queue_name, slot_id)
        if just_index:
            return idx
        base_x, base_y = QUEUE_LAYOUT[queue_name]["base"]
        dx = QUEUE_LAYOUT[queue_name]["dx"]
        dy = QUEUE_LAYOUT[queue_name]["dy"]
        return (base_x + idx * dx, base_y + idx * dy)

    # intervención (encargado)
    def request_intervention():
        global intervention_requested, last_intervention_time
        with intervention_lock:
            intervention_requested = True
            last_intervention_time = pygame.time.get_ticks() / 1000.0

    def consume_intervention() -> bool:
        global intervention_requested
        with intervention_lock:
            if intervention_requested:
                intervention_requested = False
                return True
            return False

    def stop_threads():
        for g in guests:
            g.stop()

    def set_paused(paused: bool):
        for g in guests:
            g.set_paused(paused)

    def reset_simulation():
        nonlocal guests, objs, registro_count
        global elev_in_use
        registro_count = 0
        with elev_lock:
            elev_in_use = 0

        stop_threads()
        objs = setup_mode_objects(current_mode)
        reset_queues()

        guests = []
        for slot in range(1, NUM_THREADS + 1):
            g = Guest(
                slot_id=slot,
                display_id=slot,
                start_x=random.randint(80, 220),
                start_y=random.randint(420, 600),
                recep_zone=recep_zone,
                elev_zone=elev_zone,
                safe_zone=safe_zone,
                key_zone=key_zone,
                towel_zone=towel_zone,
                get_mode=lambda: current_mode,
                shared_get=shared_get,
                shared_set=shared_set,
                get_mutex=lambda: objs.get("mutex_recepcion"),
                get_sema=lambda: objs.get("sema_elevador"),
                get_monitor=lambda: objs.get("monitor_caja"),
                get_deadlock_locks=lambda: (objs.get("lock_llave"), objs.get("lock_toalla")),
                bounds_w=W,
                bounds_h=H,
                get_queue_spot=get_queue_spot,
                get_queue_index=get_queue_index,
                dequeue_front=dequeue_front,
                enqueue_back=enqueue_back,
                remove_slot=remove_slot,
                get_next_id=get_next_id,
                elev_enter=elev_enter,
                elev_exit=elev_exit,
                elev_cap=ELEV_CAP,
                consume_intervention=consume_intervention
            )
            guests.append(g)
            g.start()

    reset_simulation()

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                stop_threads()
                pygame.quit()
                return

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    running_sim = not running_sim
                    set_paused(not running_sim)

                if event.key == pygame.K_r:
                    reset_simulation()

                if event.key == pygame.K_1:
                    current_mode = MODE_RACE
                    reset_simulation()
                elif event.key == pygame.K_2:
                    current_mode = MODE_MUTEX
                    reset_simulation()
                elif event.key == pygame.K_3:
                    current_mode = MODE_SEMAPHORE
                    reset_simulation()
                elif event.key == pygame.K_4:
                    current_mode = MODE_MONITOR
                    reset_simulation()
                elif event.key == pygame.K_5:
                    current_mode = MODE_DEADLOCK
                    reset_simulation()

                # tecla E = encargado
                if event.key == pygame.K_e and current_mode == MODE_DEADLOCK:
                    request_intervention()

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if blackout_btn.collidepoint(event.pos):
                    blackout = not blackout
                    if blackout:
                        set_paused(True)
                    else:
                        set_paused(False)

                if encargado_btn.collidepoint(event.pos) and current_mode == MODE_DEADLOCK:
                    request_intervention()

        draw_hotel_layout(screen, recep_rect, current_mode, font)

        safe_saldo = 0
        if objs.get("monitor_caja") is not None:
            safe_saldo = objs["monitor_caja"].leer()

        draw_hud(
            screen, current_mode, mode_name(current_mode),
            registro_count, running_sim,
            get_elev_in_use(), ELEV_CAP, safe_saldo, font
        )

        # marcas de fila
        for qname, info in QUEUE_LAYOUT.items():
            bx, by = info["base"]
            for i in range(NUM_THREADS):
                x = bx + info["dx"] * i
                y = by + info["dy"] * i
                pygame.draw.circle(screen, (90, 95, 110), (int(x), int(y)), 4)

        # banner deadlock
        if current_mode == MODE_DEADLOCK:
            stuck = sum(1 for g in guests if "DEADLOCK" in g.state or "espera R2" in g.state)
            if stuck >= 2:
                warn = big_font.render("⛔ DEADLOCK DETECTADO (espera circular)", True, (255, 200, 80))
                screen.blit(warn, (W // 2 - warn.get_width() // 2, 80))

            # mostrar intervención 2s
            now = pygame.time.get_ticks() / 1000.0
            if now - last_intervention_time < 2.0:
                msg = big_font.render("👷 ENCARGADO: preempción de recurso", True, (180, 220, 255))
                screen.blit(msg, (W // 2 - msg.get_width() // 2, 120))

        # draw guests
        for g in guests:
            color = (255, 80, 80) if g.blocked else (g.color_seed, 180, 255)
            pygame.draw.circle(screen, color, (int(g.x), int(g.y)), 13)
            label = font.render(str(g.display_id), True, (240, 240, 240))
            screen.blit(label, (int(g.x) - label.get_width() // 2, int(g.y) - label.get_height() // 2))
            st = font.render(g.state, True, (210, 210, 210))
            screen.blit(st, (int(g.x) - st.get_width() // 2, int(g.y) + 16))

        draw_description_box(screen, current_mode, blackout, font)

        btn_label = "APAGÓN (ON)" if blackout else "APAGÓN (OFF)"
        draw_button(screen, blackout_btn, btn_label, font, active=blackout)

        if current_mode == MODE_DEADLOCK:
            draw_button(screen, encargado_btn, "ENCARGADO (E)", font, active=False)

        if blackout:
            draw_blackout_overlay(screen)

        pygame.display.flip()
        clock.tick(60)


if __name__ == "__main__":
    main()
import time
import random
from dataclasses import dataclass

from sync_modes import MODE_RACE, MODE_MUTEX, MODE_SEMAPHORE, MODE_MONITOR, MODE_DEADLOCK


@dataclass
class RectZone:
    x: int
    y: int
    w: int
    h: int

    def center(self):
        return (self.x + self.w / 2, self.y + self.h / 2)


class Guest(__import__("threading").Thread):  # threading.Thread (requisito)
    def __init__(self,
                 slot_id: int,
                 display_id: int,
                 start_x: int, start_y: int,
                 recep_zone: RectZone,
                 elev_zone: RectZone,
                 safe_zone: RectZone,
                 key_zone: RectZone,
                 towel_zone: RectZone,
                 get_mode, shared_get, shared_set,
                 get_mutex, get_sema, get_monitor, get_deadlock_locks,
                 bounds_w: int, bounds_h: int,
                 get_queue_spot, get_queue_index,
                 dequeue_front, enqueue_back, remove_slot,
                 get_next_id,
                 elev_enter, elev_exit, elev_cap: int,
                 consume_intervention):
        super().__init__(daemon=True)

        self.slot_id = slot_id
        self.display_id = display_id
        self.x = float(start_x)
        self.y = float(start_y)

        self.recep_zone = recep_zone
        self.elev_zone = elev_zone
        self.safe_zone = safe_zone
        self.key_zone = key_zone
        self.towel_zone = towel_zone

        self.bounds_w = bounds_w
        self.bounds_h = bounds_h

        self.get_mode = get_mode
        self.shared_get = shared_get
        self.shared_set = shared_set

        self.get_mutex = get_mutex
        self.get_sema = get_sema
        self.get_monitor = get_monitor
        self.get_deadlock_locks = get_deadlock_locks

        self.get_queue_spot = get_queue_spot
        self.get_queue_index = get_queue_index
        self.dequeue_front = dequeue_front
        self.enqueue_back = enqueue_back
        self.remove_slot = remove_slot

        self.get_next_id = get_next_id

        self.elev_enter = elev_enter
        self.elev_exit = elev_exit
        self.elev_cap = elev_cap

        self.consume_intervention = consume_intervention

        self._stop = False
        self._paused = False

        self.color_seed = random.randint(60, 220)

        # movimiento y tiempos
        self.walk_speed = 0.020
        self.service_time = 1.0
        self.elevator_time = 1.3
        self.safe_time = 0.9

        self.state = "walking"
        self.blocked = False
        self._cooldown_until = 0.0

        # semáforo pipeline
        self.sem_phase = "ELEV"

        # deadlock
        self._dead_started = False
        self._dead_stage = 0   # 0 tomar R1, 1 ir/esperar R2, 2 completar
        self._holding = None   # "key" o "towel"
        self._last_try = 0.0

    # ------------------ control thread ------------------
    def stop(self):
        self._stop = True

    def set_paused(self, paused: bool):
        self._paused = paused

    # ------------------ helpers ------------------
    def _now(self):
        return time.time()

    def close_to(self, target_xy, dist=10) -> bool:
        tx, ty = target_xy
        return abs(self.x - tx) + abs(self.y - ty) < dist

    def walk_towards(self, target_xy):
        tx, ty = target_xy
        dx = tx - self.x
        dy = ty - self.y
        self.x += dx * self.walk_speed
        self.y += dy * self.walk_speed
        self.x = max(20, min(self.x, self.bounds_w - 20))
        self.y = max(20, min(self.y, self.bounds_h - 20))

    def respawn_new_guest(self):
        # nuevo huésped (ID creciente)
        self.display_id = self.get_next_id()
        self.color_seed = random.randint(60, 220)

        # entrada
        self.x = random.randint(80, 220)
        self.y = random.randint(self.bounds_h - 200, self.bounds_h - 80)

        self.blocked = False
        self._cooldown_until = self._now() + 0.35

        # reset fases
        self.sem_phase = "ELEV"
        self._dead_started = False
        self._dead_stage = 0
        self._holding = None
        self._last_try = 0.0

    def finish_service_and_advance_queue(self, queue_name: str):
        self.dequeue_front(queue_name)
        self.respawn_new_guest()
        self.enqueue_back(queue_name, self.slot_id)

    # ------------------ main loop ------------------
    def run(self):
        while not self._stop:
            if self._paused:
                time.sleep(0.05)
                continue

            if self._now() < self._cooldown_until:
                time.sleep(0.02)
                continue

            mode = self.get_mode()

            if mode == MODE_SEMAPHORE:
                self.flow_semaphore_pipeline()
            elif mode == MODE_DEADLOCK:
                self.flow_deadlock_with_encargado()
            elif mode == MODE_MONITOR:
                self.flow_monitor()
            else:
                self.flow_reception(mode)

            time.sleep(0.02)

    # ------------------ MODE 1/2: recepción ------------------
    def flow_reception(self, mode):
        q = "recep"
        spot = self.get_queue_spot(q, self.slot_id)
        self.state = "fila recepción"
        self.walk_towards(spot)

        if not self.close_to(spot, 10):
            return

        idx = self.get_queue_index(q, self.slot_id)

        # Modo 1: carrera -> 2 atendidos sin lock
        if mode == MODE_RACE:
            if idx < 2:
                self.state = "ATENDIDO (NO LOCK)"
                self.blocked = False
                self.shared_set(self.shared_get() + 1)
                time.sleep(self.service_time)
                self.finish_service_and_advance_queue(q)
            return

        # Modo 2: mutex -> solo idx==0 entra con lock
        if idx == 0:
            lock = self.get_mutex()
            if lock and lock.acquire(False):
                try:
                    self.state = "ATENDIDO (MUTEX)"
                    self.blocked = False
                    self.shared_set(self.shared_get() + 1)
                    time.sleep(self.service_time)
                finally:
                    lock.release()
                self.finish_service_and_advance_queue(q)
            else:
                self.blocked = True
                self.state = "ESPERANDO (mutex)"
        else:
            self.blocked = False

    # ------------------ MODE 3: semáforo elevador->recepción ------------------
    def flow_semaphore_pipeline(self):
        if self.sem_phase == "ELEV":
            q = "elev"
            spot = self.get_queue_spot(q, self.slot_id)
            self.state = "fila elevador"
            self.walk_towards(spot)

            if not self.close_to(spot, 10):
                return

            idx = self.get_queue_index(q, self.slot_id)
            if idx >= 2:
                return

            sema = self.get_sema()
            if sema is None:
                return

            if not sema.acquire(False):
                self.blocked = True
                self.state = "ESPERANDO elevador"
                return

            try:
                # sale de la cola al entrar
                self.remove_slot(q, self.slot_id)
                self.elev_enter()

                self.blocked = False
                self.state = "EN ELEVADOR"
                time.sleep(self.elevator_time)
            finally:
                self.elev_exit()
                sema.release()

            # fase recepción
            self.sem_phase = "RECEP"
            self.enqueue_back("recep", self.slot_id)
            return

        if self.sem_phase == "RECEP":
            q2 = "recep"
            spot2 = self.get_queue_spot(q2, self.slot_id)
            self.state = "fila recepción"
            self.walk_towards(spot2)

            if self.close_to(spot2, 10):
                idx2 = self.get_queue_index(q2, self.slot_id)
                if idx2 == 0:
                    self.state = "ATENDIDO (post elevador)"
                    self.blocked = False
                    self.shared_set(self.shared_get() + 1)
                    time.sleep(self.service_time)
                    self.finish_service_and_advance_queue(q2)
            return

    # ------------------ MODE 4: monitor ------------------
    def flow_monitor(self):
        q = "safe"
        spot = self.get_queue_spot(q, self.slot_id)
        self.state = "fila caja fuerte"
        self.walk_towards(spot)

        if not self.close_to(spot, 10):
            return

        idx = self.get_queue_index(q, self.slot_id)
        if idx != 0:
            return

        monitor = self.get_monitor()
        if monitor is None:
            return

        self.state = "USANDO CAJA FUERTE"
        self.blocked = False
        monitor.depositar(1)
        time.sleep(self.safe_time)
        self.shared_set(self.shared_get() + 1)
        self.finish_service_and_advance_queue(q)

    # ------------------ MODE 5: deadlock + encargado ------------------
    def flow_deadlock_with_encargado(self):
        # Encargado interviene: víctima suelta su recurso y respawnea
        if self.consume_intervention():
            if self.slot_id % 2 == 1 and self._holding is not None:
                self.preempt_and_abort()
            return

        q = "dead"
        spot = self.get_queue_spot(q, self.slot_id)

        # Solo 2 participan (los primeros)
        if not self._dead_started:
            self.state = "fila deadlock"
            self.walk_towards(spot)
            if not self.close_to(spot, 10):
                return

            idx = self.get_queue_index(q, self.slot_id)
            if idx >= 2:
                self.state = "observando"
                return

            self.remove_slot(q, self.slot_id)
            self._dead_started = True
            self._dead_stage = 0
            self._holding = None
            self._last_try = 0.0
            self.blocked = False

        lock_key, lock_towel = self.get_deadlock_locks()
        if lock_key is None or lock_towel is None:
            return

        # par: R1=LLAVE -> R2=TOALLA
        # impar: R1=TOALLA -> R2=LLAVE
        first_is_key = (self.slot_id % 2 == 0)

        # Stage 0: ir por R1 y tomarlo
        if self._dead_stage == 0:
            z1 = self.key_zone if first_is_key else self.towel_zone
            self.state = "buscando R1"
            self.walk_towards(z1.center())

            if self.close_to(z1.center(), 14):
                if first_is_key:
                    if lock_key.acquire(False):
                        self._holding = "key"
                        self.state = "tiene R1 (LLAVE)"
                        self._dead_stage = 1
                        self.blocked = False
                    else:
                        self.blocked = True
                        self.state = "espera LLAVE"
                else:
                    if lock_towel.acquire(False):
                        self._holding = "towel"
                        self.state = "tiene R1 (TOALLA)"
                        self._dead_stage = 1
                        self.blocked = False
                    else:
                        self.blocked = True
                        self.state = "espera TOALLA"
            return

        # Stage 1: caminar hacia R2 y tratar de tomarlo (aquí se ve la espera circular)
        if self._dead_stage == 1:
            z2 = self.towel_zone if first_is_key else self.key_zone

            self.state = "va por R2"
            self.walk_towards(z2.center())

            if not self.close_to(z2.center(), 14):
                return

            now = self._now()
            if now - self._last_try < 0.4:
                self.state = "espera R2 (DEADLOCK)"
                self.blocked = True
                return
            self._last_try = now

            self.state = "intentando R2"
            self.blocked = True

            got2 = lock_towel.acquire(False) if first_is_key else lock_key.acquire(False)
            if not got2:
                self.state = "espera R2 (DEADLOCK)"
                return

            # Si lo logra (normalmente solo después del encargado), completa y libera
            self._dead_stage = 2
            self.blocked = False
            self.state = "COMPLETÓ tarea"
            return

        # Stage 2: simular tarea + liberar recursos + respawn
        if self._dead_stage == 2:
            time.sleep(1.0)

            try:
                lock_key.release()
            except Exception:
                pass
            try:
                lock_towel.release()
            except Exception:
                pass

            self.respawn_new_guest()
            self.enqueue_back("dead", self.slot_id)
            return

    def preempt_and_abort(self):
        """Encargado: preempción -> la víctima suelta su recurso y se reinicia."""
        lock_key, lock_towel = self.get_deadlock_locks()

        if self._holding == "key":
            try:
                lock_key.release()
            except Exception:
                pass
        if self._holding == "towel":
            try:
                lock_towel.release()
            except Exception:
                pass

        self.state = "ABORTADO (encargado)"
        self.blocked = False
        self.respawn_new_guest()
        self.enqueue_back("dead", self.slot_id)
import threading

MODE_RACE = 1
MODE_MUTEX = 2
MODE_SEMAPHORE = 3
MODE_MONITOR = 4
MODE_DEADLOCK = 5

def mode_name(m: int) -> str:
    return {
        MODE_RACE: "Race condition (sin control)",
        MODE_MUTEX: "Mutex (recepción 1 a la vez)",
        MODE_SEMAPHORE: "Semáforo (elevadores cupo=2)",
        MODE_MONITOR: "Monitor (caja fuerte protegida)",
        MODE_DEADLOCK: "Deadlock (espera circular)",
    }.get(m, "Modo desconocido")

class MonitorCajaFuerte:
    def __init__(self):
        self._lock = threading.Lock()
        self._saldo = 0

    def depositar(self, monto: int) -> int:
        with self._lock:
            self._saldo += monto
            return self._saldo

    def leer(self) -> int:
        with self._lock:
            return self._saldo

def setup_mode_objects(mode: int) -> dict:
    objs = {}
    if mode == MODE_MUTEX:
        objs["mutex_recepcion"] = threading.Lock()
    if mode == MODE_SEMAPHORE:
        objs["sema_elevador"] = threading.Semaphore(2)
    if mode == MODE_MONITOR:
        objs["monitor_caja"] = MonitorCajaFuerte()
    if mode == MODE_DEADLOCK:
        objs["lock_llave"] = threading.Lock()
        objs["lock_toalla"] = threading.Lock()
    return objs
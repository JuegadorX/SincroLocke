"""Lo que hace el lanzador por dentro: guardar ajustes, preparar la ROM, vigilar la partida y enviarla."""
import ctypes as C, json, os, subprocess, sys, threading, time
from ctypes import wintypes as W

from . import parche, rom
from .lector import Cerrado, Partida, Proceso, Vigilante
from .red import Rechazado, SinRed

AJUSTES = os.path.join(os.environ.get("APPDATA", "."), "Sincrolocke")


class _Blob(C.Structure):
    _fields_ = [("n", W.DWORD), ("p", C.POINTER(C.c_char))]


def _dpapi(funcion, d):
    """Cifrado de Windows ligado a tu usuario: el token guardado no sirve en otro ordenador ni en otra cuenta."""
    b = C.create_string_buffer(d, len(d))
    e, s = _Blob(len(d), C.cast(b, C.POINTER(C.c_char))), _Blob()
    if not getattr(C.windll.crypt32, funcion)(C.byref(e), None, None, None, None, 1, C.byref(s)):
        raise OSError("No se puede usar el cifrado de Windows")
    r = C.string_at(s.p, s.n)
    C.windll.kernel32.LocalFree.argtypes = [C.c_void_p]
    C.windll.kernel32.LocalFree(s.p)
    return r


def cargar_ajustes():
    try:
        with open(os.path.join(AJUSTES, "ajustes.json"), encoding="utf8") as f:
            a = json.load(f)
        if a.get("token"):
            a["token"] = _dpapi("CryptUnprotectData", bytes.fromhex(a["token"])).decode()
        return a
    except (OSError, ValueError):
        return {}


def guardar_ajustes(a):
    os.makedirs(AJUSTES, exist_ok=True)
    a = dict(a)
    if a.get("token"):
        a["token"] = _dpapi("CryptProtectData", a["token"].encode()).hex()
    escribir(os.path.join(AJUSTES, "ajustes.json"), json.dumps(a).encode())


def escribir(ruta, d):
    with open(ruta + ".tmp", "wb") as f:
        f.write(d)
    os.replace(ruta + ".tmp", ruta)


def carpeta_lockes():
    base = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "lockes")


def preparar_rom(srv, locke, original):
    """Deja la ROM del locke lista y comprobada, y devuelve su ruta. La partida guardada vive a su lado."""
    c = os.path.join(carpeta_lockes(), str(int(locke["id"])))
    os.makedirs(c, exist_ok=True)
    destino = os.path.join(c, "locke.nds")
    if os.path.exists(destino):
        with open(destino, "rb") as f:
            if parche.huella(f.read()) == locke["final_sha"]:
                return destino
    with open(original, "rb") as f:
        base = f.read(parche.MAX + 1)
    p = srv.pedir("GET", f"/api/lockes/{int(locke['id'])}/parche", binario=True)
    if parche.huella(p) != locke["parche_sha"]:
        raise parche.ParcheMalo("El parche ha llegado dañado. Prueba otra vez.")
    escribir(destino, parche.aplicar(base, p, locke["base_sha"], locke["final_sha"], locke["final_tam"]))
    return destino


def trucos_activos(melonds):
    try:
        with open(os.path.join(os.path.dirname(melonds), "melonDS.toml"), encoding="utf8") as f:
            return any(l.replace(" ", "").strip() == "EnableCheats=true" for l in f)
    except OSError:
        return False


class Sesion(threading.Thread):
    """Lanza melonDS, vigila la partida y envía los cambios. `avisa(texto)` y `fin()` se llaman desde este hilo."""

    def __init__(self, srv, locke, melonds, ruta_rom, avisa, fin):
        super().__init__(daemon=True)
        self.srv, self.id, self.melonds, self.rom, self.avisa, self.fin = srv, int(locke["id"]), melonds, ruta_rom, avisa, fin
        self.cola_ruta = os.path.join(os.path.dirname(ruta_rom), "pendiente.json")
        self.cola, self.estado, self.cajas = [], None, None
        self.cerrojo, self.hay, self.acabado = threading.Lock(), threading.Event(), False
        self.seguido, self.trucos = False, trucos_activos(melonds)
        try:                                                    # sucesos que se quedaron sin enviar la última vez
            with open(self.cola_ruta, encoding="utf8") as f:
                self.cola = json.load(f)[:2000]
        except (OSError, ValueError):
            pass

    def run(self):
        envio = threading.Thread(target=self._enviar, daemon=True)
        envio.start()
        try:
            self._vigilar()
        except Exception as e:
            self.avisa(f"Error: {e}")
        self.acabado = True
        self.hay.set()
        envio.join(30)
        self.avisa("melonDS cerrado." if not self.cola else "melonDS cerrado. Quedan datos por enviar: saldrán la próxima vez.")
        self.fin()

    def _vigilar(self):
        with open(self.rom, "rb") as f:
            curvas = rom.curvas(f.read())
        juego = subprocess.Popen([self.melonds, self.rom], cwd=os.path.dirname(self.melonds))
        proceso = Proceso(juego.pid)
        vigilante, partida, t_cajas = None, None, 0
        self.avisa("Juego abierto. Esperando a que cargue la partida…")
        try:
            while juego.poll() is None:
                try:
                    if not partida or not partida.viva():
                        partida = Partida(proceso, curvas)
                        vigilante = Vigilante(partida)
                        self.seguido = False
                    estado, sucesos = vigilante.mirar()
                    cajas = None
                    if estado and time.monotonic() - t_cajas > 2:
                        cajas, t_cajas = partida.cajas(), time.monotonic()
                except Cerrado:
                    partida = None
                    time.sleep(1)
                    continue
                if estado:
                    with self.cerrojo:
                        self.estado, self.cajas = estado, cajas or self.cajas
                        if sucesos:
                            self.cola += sucesos
                            escribir(self.cola_ruta, json.dumps(self.cola, ensure_ascii=False).encode())
                    if sucesos:
                        self.hay.set()
                time.sleep(.05)
        finally:
            proceso.cerrar()

    def _enviar(self):
        ultimo, ultimas_cajas, t, espera = None, None, 0, 2
        while True:
            self.hay.wait(espera)
            self.hay.clear()
            with self.cerrojo:
                estado, cajas, n = self.estado, self.cajas, min(len(self.cola), 100)
                sucesos = self.cola[:n]
            # El reloj del juego cambia cada segundo: por sí solo no merece un envío
            fijo = estado and {k: x for k, x in estado.items() if k != "tiempo"}
            if estado and (sucesos or fijo != ultimo or cajas != ultimas_cajas or time.monotonic() - t > 10 or self.acabado):
                d = dict(seguido=self.seguido, trucos=self.trucos, estado=estado, sucesos=sucesos)
                if cajas is not None and cajas != ultimas_cajas:
                    d["cajas"] = cajas
                try:
                    self.srv.pedir("POST", f"/api/cliente/lockes/{self.id}/datos", d)
                except SinRed:
                    self.avisa("Sin conexión con el servidor. Sigo guardando y reintentando…")
                    if self.acabado:
                        return
                    espera = min(espera * 2, 30)
                    continue
                except Rechazado as e:
                    self.avisa(f"El servidor no acepta los datos: {e}")
                    if self.acabado or e.codigo == 401:
                        return
                    espera = 30
                    continue
                espera, t, ultimo, ultimas_cajas = 2, time.monotonic(), fijo, cajas
                self.seguido, self.trucos = True, False
                with self.cerrojo:
                    del self.cola[:n]
                    escribir(self.cola_ruta, json.dumps(self.cola, ensure_ascii=False).encode())
                self.avisa(f"En directo: {estado['nombre']}, {len(estado['equipo'])} en el equipo. Último envío {time.strftime('%H:%M:%S')}")
            if self.acabado and not self.cola:
                return

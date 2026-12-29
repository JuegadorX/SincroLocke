"""Lo que hace el lanzador por dentro: guardar ajustes, preparar la ROM, vigilar la partida y enviarla."""
import ctypes as C, glob, json, os, subprocess, sys, threading, time
from ctypes import wintypes as W

from . import parche, rom
from .lector import Cerrado, Partida, Proceso, Vigilante
from .melonds import ajustes, carpetas, estado as tecla_estado
from .nube import Nube, huella, leer
from .red import Rechazado, SinRed

CADA_PUNTO, CADA_SUBIDA = 60, 170                       # segundos entre autoguardados y entre copias al servidor (unos 2 MB)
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


CARPETA = [None]


def carpeta_lockes():
    return CARPETA[0] or os.path.join(_junto_al_exe(), "lockes")


def _junto_al_exe():
    return os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__)))


def _sitios(a):
    casa = os.path.expanduser("~")
    s = [_junto_al_exe(), *(os.path.dirname(a[k]) for k in ("melonds", "original") if a.get(k)), *(os.path.join(casa, x) for x in ("Downloads", "Desktop", "OneDrive/Desktop"))]
    return list(dict.fromkeys(os.path.normpath(x) for x in s if os.path.isdir(x)))


def buscar_carpeta(a):
    """Dónde están las partidas, aunque se haya cambiado de sitio el lanzador: la carpeta de siempre o la que tenga la partida más reciente."""
    if a.get("lockes") and os.path.isdir(a["lockes"]):
        CARPETA[0] = a["lockes"]
        return
    mejor = (0, os.path.join(_junto_al_exe(), "lockes"))
    for s in _sitios(a):
        for f in glob.glob(os.path.join(glob.escape(s), "lockes", "*", "locke.sav")):
            mejor = max(mejor, (os.stat(f).st_mtime, os.path.dirname(os.path.dirname(f))))
    CARPETA[0] = a["lockes"] = mejor[1]


def buscar_archivos(a, base_sha):
    """Encuentra melonDS y la ROM original cerca del lanzador, para no tener que elegirlos."""
    r, dentro = {}, []
    for s in _sitios(a):
        for p in ("*", "*/*", "*/*/*") if s == _sitios(a)[0] else ("*", "*/*"):
            dentro += [f for f in glob.glob(os.path.join(glob.escape(s), p)) if f.lower().endswith((".nds", ".exe"))][:500]
    if not os.path.isfile(a.get("melonds") or ""):
        m = next((f for f in dentro if os.path.basename(f).lower() == "melonds.exe"), None)
        r.update(melonds=m) if m else None
    if not os.path.isfile(a.get("original") or ""):
        for f in dict.fromkeys(dentro):
            if f.lower().endswith(".nds") and os.path.basename(f) != "locke.nds" and os.path.getsize(f) <= parche.MAX and huella(leer(f)) == base_sha:
                r["original"] = f
                break
    return r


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


UNA_A_UNA = threading.Lock()


def preparar_partida(srv, locke, melonds, ruta_rom, usuario):
    """Coge el turno en el servidor y decide con qué partida se sigue. Devuelve (nube, decisión)."""
    con_sav, con_estado = carpetas(melonds)
    n = Nube(srv, locke, ruta_rom, escribir, con_estado, usuario)
    n.con_sav = con_sav
    with UNA_A_UNA:
        d = n.abrir()
    return n, d if con_sav else dict(que="local")


def subir_partidas(srv, lockes, melonds, usuario):
    """Al abrir el lanzador: lo que se jugó aquí y no está en el servidor se sube solo. Devuelve los nombres de los lockes subidos."""
    con_sav, con_estado = carpetas(melonds) if melonds else (True, True)
    subidas = []
    for l in lockes if con_sav else ():
        ruta = os.path.join(carpeta_lockes(), str(int(l["id"])), "locke.nds")
        n = Nube(srv, l, ruta, escribir, con_estado, usuario)
        if not l["final_sha"] or not os.path.exists(n.sav):
            continue
        with UNA_A_UNA:
            n.mirar_local()
            # si la ROM no es la de esta cuenta, la partida tampoco
            if n.local["sucio"] and huella(leer(ruta)) == l["final_sha"] and n.subir_pendiente():
                subidas.append(l["nombre"])
    return subidas


def trucos_activos(melonds):
    a = ajustes(melonds)
    return any(d.get("EnableCheats") is True for d in (a, *a.values()) if isinstance(d, dict))


class Sesion(threading.Thread):
    """Lanza melonDS, vigila la partida y envía los cambios. `avisa(texto)` y `fin()` se llaman desde este hilo."""

    def __init__(self, srv, locke, melonds, ruta_rom, nube, avisa, fin):
        super().__init__(daemon=True)
        self.srv, self.id, self.melonds, self.rom, self.avisa, self.fin = srv, int(locke["id"]), melonds, ruta_rom, avisa, fin
        self.nube = nube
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
        self.copia = threading.Thread(target=self._copiar, daemon=True)
        self.copia.start()
        try:
            self._vigilar()
        except Exception as e:
            self.avisa(f"Error: {e}")
        if self.nube.con_sav:                                   # lo que melonDS haya escrito al cerrarse
            self._mirar_sav(True)
        self.acabado = True
        self.hay.set()
        envio.join(30)
        self.copia.join(60)
        if not self.nube.cortada and not self.nube.subir():
            self.avisa("melonDS cerrado. No se ha podido copiar tu partida al servidor: saldrá la próxima vez.")
            return self.fin()
        self.avisa("melonDS cerrado." if not self.cola else "melonDS cerrado. Quedan datos por enviar: saldrán la próxima vez.")
        self.fin()

    def _vigilar(self):
        with open(self.rom, "rb") as f:
            curvas = rom.curvas(f.read())
        juego = subprocess.Popen([self.melonds, self.rom], cwd=os.path.dirname(self.melonds))
        proceso = Proceso(juego.pid)
        vigilante, partida, t_cajas = None, None, 0
        self.sav_visto = self.sav_quieto = huella(leer(self.nube.sav))
        self.t_punto, ficha, t_sav, memoria = time.monotonic(), self.nube.ficha(), 0, None
        self.avisa("Juego abierto. Esperando a que cargue la partida…")
        try:
            while juego.poll() is None:
                try:
                    if not partida or not partida.viva():
                        partida = Partida(proceso, curvas)
                        if ficha:
                            if self._cargar_punto(juego, partida, ficha):
                                memoria = ficha.get("memoria")
                            ficha = partida = None              # la memoria del juego es otra: se vuelve a buscar todo
                            continue
                        vigilante, memoria = Vigilante(partida, memoria), None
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
                    ahora = time.monotonic()
                    if self.nube.con_sav and ahora - t_sav > 1:
                        t_sav = ahora
                        if self._mirar_sav():                   # ha guardado dentro del juego: el punto tiene que ser posterior
                            self.t_punto = -CADA_PUNTO
                    if self.nube.con_estado and ahora - self.t_punto > CADA_PUNTO:
                        self.t_punto = ahora
                        self._guardar_punto(juego, vigilante)
                time.sleep(.05)
        finally:
            proceso.cerrar()

    # --- autoguardado y copia en el servidor ---
    def _cargar_punto(self, juego, partida, ficha):
        """Sigue donde lo dejó: pide a melonDS su estado 8 y comprueba en la memoria del juego que ha entrado."""
        self.avisa("Recuperando el punto donde lo dejaste…")
        for _ in range(10):
            tecla_estado(juego.pid, False)
            time.sleep(.8)
            if juego.poll() is not None:
                return False
            try:                                                # el estado trae otra memoria: hay que volver a localizar los datos
                j = partida._buscar_bloques() and partida.jugador()
            except Cerrado:
                continue
            if j and j["tiempo"] >= ficha["tiempo"]:
                return True
        if juego.poll() is None:                                # que el próximo autoguardado no lo pise
            os.replace(self.nube.ml, self.nube.ml + ".anterior")
        self.avisa("No se ha podido recuperar el autoguardado. Sigues desde lo último que guardaste en el juego.")
        return False

    def _guardar_punto(self, juego, vigilante):
        if self.nube.cortada or vigilante.tiempo is None:
            return
        fecha = lambda: os.stat(self.nube.ml).st_mtime_ns if os.path.exists(self.nube.ml) else 0
        antes, tiempo, memoria = fecha(), vigilante.tiempo, vigilante.memoria()
        tecla_estado(juego.pid, True)
        for _ in range(10):
            if fecha() != antes:
                time.sleep(.05)
                self.nube.anotar_punto(tiempo, memoria)
                return
            time.sleep(.03)

    def _mirar_sav(self, ya=False):
        """True cuando melonDS ha terminado de escribir una partida nueva (dos lecturas iguales seguidas)."""
        h = huella(leer(self.nube.sav))
        quieto, self.sav_quieto = h == self.sav_quieto or ya, h
        if not h or not quieto or h == self.sav_visto:
            return False
        self.sav_visto = h
        self.nube.poner("sav", (self.estado or {}).get("tiempo"))
        self.t_copia = 0
        return True

    def _copiar(self):
        """En su propio hilo: subir unos megas no puede frenar la vigilancia."""
        self.t_copia, espera = time.monotonic() - CADA_SUBIDA + 20, 0
        if self.nube.con_sav and self.nube.local["sucio"]:     # quedó algo sin subir, o es la primera vez
            self.nube.poner_todo()
        while not self.acabado and not self.nube.cortada:
            time.sleep(1)
            if self.nube.espera and time.monotonic() - self.t_copia > CADA_SUBIDA + espera:
                time.sleep(2)                                   # que dé tiempo al punto que sigue a cada guardado
                self.t_copia = time.monotonic()
                espera = 0 if self.nube.subir() else 60
        if self.nube.cortada:
            self.avisa("El servidor no recibe esta partida: la has abierto en otro dispositivo. Cierra melonDS.")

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
                d = dict(seguido=self.seguido, trucos=self.trucos, estado=estado, sucesos=sucesos, turno=self.nube.turno)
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
                    if e.codigo == 409:
                        self.nube.cortada = True
                        return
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

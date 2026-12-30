"""La pantalla en directo de quien juega. Solo en memoria: la última imagen de cada uno, y solo mientras alguien mira."""
import asyncio, contextlib, time

ESPERA_JUGADOR, ESPERA_MIRON = 10, 3          # segundos que se deja abierta una petición sin novedades
MAX_MIRONES = 12                              # personas mirando en todo el servidor: lo que aguanta la subida de una casa
MAX_POR_MIRON = 6                             # pantallas de cada una. La web abre cuatro, y al cambiar una por otra la vieja aún cuenta unos segundos
MAX_IMAGEN = 80 * 1024


class Pantalla:
    def __init__(self):
        self.imagen, self.pausa, self.n, self.visto = None, False, 0, 0.0
        self.mirones, self.cambio = {}, asyncio.Event()      # mirones: usuario -> [nombre, última vez]

    def viva(self):
        return time.monotonic() - self.visto < ESPERA_JUGADOR + 4

    def miran(self):
        t = time.monotonic()
        self.mirones = {u: x for u, x in self.mirones.items() if t - x[1] < ESPERA_MIRON + 3}
        return sorted(n for n, _ in self.mirones.values())

    def avisa(self):
        self.cambio.set()
        self.cambio = asyncio.Event()

    async def hasta(self, listo, segundos):
        fin = time.monotonic() + segundos
        while not listo() and (queda := fin - time.monotonic()) > 0:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.cambio.wait(), queda)


class Pantallas:
    def __init__(self):
        self.todas = {}                       # (locke, usuario) -> Pantalla

    def viva(self, locke, usuario):
        p = self.todas.get((locke, usuario))
        return p if p and p.viva() else None

    def juega(self, locke, usuario):
        """El jugador da señales. Devuelve su pantalla y si acaba de llegar."""
        self.todas = {k: p for k, p in self.todas.items() if p.viva()}
        nueva = (locke, usuario) not in self.todas
        p = self.todas.setdefault((locke, usuario), Pantalla())
        p.visto = time.monotonic()
        return p, nueva

    def mira(self, p, u):
        """Apunta a quien mira. False si ya no cabe nadie más o ya mira demasiadas."""
        for x in self.todas.values():
            x.miran()
        nuevo, miran = u["id"] not in p.mirones, [k for x in self.todas.values() for k in x.mirones]
        if nuevo and (miran.count(u["id"]) >= MAX_POR_MIRON or len({*miran, u["id"]}) > MAX_MIRONES):
            return False
        p.mirones[u["id"]] = [u["nombre"], time.monotonic()]
        if nuevo:
            p.avisa()                         # el jugador estaba esperando para empezar a mandar
        return True

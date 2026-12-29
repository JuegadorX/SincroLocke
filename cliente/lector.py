"""Lee en directo una partida de HeartGold/SoulSilver abierta en melonDS (Windows).

Solo lectura: abre el proceso sin permiso de escritura. Los datos se localizan por su estructura y no por
direcciones fijas, así que sirve para cualquier idioma y para ROM randomizadas.
Estructuras: descompilación pública https://github.com/pret/pokeheartgold
"""
import ctypes as C
import struct
from ctypes import wintypes as W

from .rom import nivel as nivel_por_exp

RAM, TAM = 0x02000000, 0x400000
FIRMAS = (b"POKEMON HG\0\0IPK", b"POKEMON SS\0\0IPG")
CABECERA_1 = struct.pack("<3I", 1, 0x30, 0x60)        # bloque 1 (datos del jugador) de la tabla de SaveData
ORDEN = [(0,1,2,3),(0,1,3,2),(0,2,1,3),(0,3,1,2),(0,2,3,1),(0,3,2,1),(1,0,2,3),(1,0,3,2),(2,0,1,3),(3,0,1,2),(2,0,3,1),(3,0,2,1),
         (1,2,0,3),(1,3,0,2),(2,1,0,3),(3,1,0,2),(2,3,0,1),(3,2,0,1),(1,2,3,0),(1,3,2,0),(2,1,3,0),(3,1,2,0),(2,3,1,0),(3,2,1,0)]
SIGNOS = dict(zip(range(0x1A9, 0x1C6), "¡¿!?,.…·/‘’“”„«»()♂♀+-*#=&~:;")) | {0x1DE: " ", 0x1: " ", 0x1D2: "%", 0x1A3: "ª", 0x1A4: "º"}


class Cerrado(Exception):
    """melonDS se ha cerrado o ya no hay partida."""


def _letra(c):
    for desde, hasta, base in ((0x121, 0x12A, 48), (0x12B, 0x144, 65), (0x145, 0x15E, 97), (0x15F, 0x19E, 0xC0)):
        if desde <= c <= hasta:
            return chr(base + c - desde)
    return SIGNOS.get(c, "?")


def texto(b):
    r = ""
    for (c,) in struct.iter_unpack("<H", b):
        if c == 0xFFFF:
            break
        r += _letra(c)
    return r


def cifrar(d, s):
    w = list(struct.unpack("<%dH" % (len(d) // 2), d))
    for i in range(len(w)):
        s = (s * 0x41C64E6D + 0x6073) & 0xFFFFFFFF
        w[i] ^= s >> 16
    return struct.pack("<%dH" % len(w), *w)


def pokemon(b, curvas=None):
    """Devuelve los datos, None si el hueco está vacío, o False si el juego lo está escribiendo ahora mismo."""
    pid, fl, suma = struct.unpack_from("<IHH", b)
    if not any(b[:0x88]):
        return None
    c = b[8:0x88] if fl & 2 else cifrar(b[8:0x88], suma)
    if sum(struct.unpack("<64H", c)) & 0xFFFF != suma:
        return False
    A, B, N, D = [c[i * 32:i * 32 + 32] for i in ORDEN[(pid >> 13 & 31) % 24]]
    especie, objeto, ot, exp = struct.unpack_from("<HHII", A)
    if not especie:
        return None
    if especie > 493:
        return False
    iv = struct.unpack_from("<I", B, 0x10)[0]
    r = dict(
        uid="%08x%s" % (pid, "s" if especie == 292 else ""),    # Shedinja comparte identificador con Ninjask
        especie=especie, mote=texto(N[:22]), objeto=objeto, exp=exp, amistad=A[0xC], habilidad=A[0xD], naturaleza=pid % 25,
        movs=[m for m in struct.unpack_from("<4H", B) if m], ivs=[iv >> 5 * i & 31 for i in range(6)], evs=list(A[0x10:0x16]),
        shiny=((ot >> 16) ^ (ot & 0xFFFF) ^ (pid >> 16) ^ (pid & 0xFFFF)) < 8, huevo=bool(iv >> 30 & 1),
        genero=B[0x18] >> 1 & 3, forma=B[0x18] >> 3, lugar=struct.unpack_from("<H", B, 0x1E)[0], nivel_captura=D[0x1C] & 127)
    if len(b) >= 0xEC:
        p = b[0x88:0xEC] if fl & 1 else cifrar(b[0x88:0xEC], pid)
        r["estado"], r["nivel"] = struct.unpack_from("<IB", p)
        r["ps"], r["ps_max"] = struct.unpack_from("<2H", p, 6)
        if r["nivel"] > 100 or r["ps"] > r["ps_max"] or r["ps_max"] > 999:
            return False
    else:
        r["nivel"] = nivel_por_exp(curvas[especie] if curvas else 0, exp)
    return r


class _MBI(C.Structure):
    _fields_ = [("Base", C.c_uint64), ("AllocBase", C.c_uint64), ("AllocProt", W.DWORD), ("Part", W.WORD),
                ("Size", C.c_uint64), ("State", W.DWORD), ("Protect", W.DWORD), ("Type", W.DWORD)]


class Proceso:
    def __init__(self, pid):
        self.k = k = C.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = W.HANDLE
        k.CloseHandle.argtypes = [W.HANDLE]
        k.ReadProcessMemory.argtypes = [W.HANDLE, C.c_uint64, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t)]
        k.VirtualQueryEx.argtypes = [W.HANDLE, C.c_uint64, C.POINTER(_MBI), C.c_size_t]
        k.VirtualQueryEx.restype = C.c_size_t
        self.h = k.OpenProcess(0x0410, False, pid)              # consultar + leer
        if not self.h:
            raise Cerrado()

    def leer(self, a, n):
        b, g = C.create_string_buffer(n), C.c_size_t()
        self.k.ReadProcessMemory(self.h, a, b, n, C.byref(g))
        return b.raw[:g.value]

    def regiones(self):
        a, m = 0, _MBI()
        while a < 1 << 47 and self.k.VirtualQueryEx(self.h, a, C.byref(m), C.sizeof(m)):
            if m.State == 0x1000 and not m.Protect & 0x101 and 0x1000 <= m.Size <= 1 << 30:
                yield m.Base, m.Size
            a = m.Base + m.Size

    def cerrar(self):
        self.k.CloseHandle(self.h)


def _apariciones(d, aguja):
    i = d.find(aguja)
    while i >= 0:
        yield i
        i = d.find(aguja, i + 1)


class Partida:
    """Una partida en marcha. `mem` es cualquier cosa con leer(dirección, bytes) y regiones()."""

    def __init__(self, mem, curvas=None):
        self.mem, self.curvas = mem, curvas
        self._cajas_crudas = self._cajas = None
        for self.base in self._bases():
            if self._buscar_bloques():
                return
        raise Cerrado()

    def _bases(self):
        dudosas = []
        for b, t in self.mem.regiones():
            d = self.mem.leer(b, t)
            for f in FIRMAS:                                    # copia de la cabecera de la ROM en RAM+0x3FFE00
                for i in _apariciones(d, f):
                    base = b + i - 0x3FFE00
                    if base % 0x1000:                           # la memoria de la consola empieza en página; lo demás suelen ser
                        dudosas.append(base)                    # estados guardados, que son copias paradas
                    else:
                        yield base
        yield from dudosas

    def _buscar_bloques(self):
        r = self.mem.leer(self.base, TAM)
        if len(r) != TAM:
            return False
        for i in _apariciones(r, CABECERA_1):
            i -= 16
            if i < 0x23014 or i % 4 or i + 672 > TAM:
                continue
            t = [struct.unpack_from("<3I", r, i + 16 * n) for n in range(42)]
            if all(x[0] == n for n, x in enumerate(t)) and t[41][1] == 0x12300:
                self.tabla, self.tabla_cruda = i + RAM, r[i:i + 28]
                self.b = [i + RAM - 0x23014 + 0x10 + x[2] for x in t]
                return True
        return False

    def leer(self, a, n):
        r = self.mem.leer(self.base + a - RAM, n)
        if len(r) != n:
            raise Cerrado()
        return r

    def viva(self):
        """False si el juego se ha reiniciado y hay que volver a buscarlo todo."""
        t = self.leer(self.tabla, 28)
        return t[:12] == self.tabla_cruda[:12] and t[16:28] == self.tabla_cruda[16:28]

    def jugador(self):
        d = self.leer(self.b[1], 0x30)
        nombre, ident, dinero = texto(d[4:20]), *struct.unpack_from("<2I", d, 0x14)
        h, m, s = struct.unpack_from("<HBB", d, 0x26)
        # Durante la presentación el nombre aún son ceros sin terminador y no hay número de entrenador
        if not ident or not nombre or len(nombre) > 7 or "?" in nombre or m > 59 or s > 59 or dinero > 999999 or h > 999:
            return None                                         # todavía en la presentación del juego
        return dict(nombre=nombre, entrenador=ident, dinero=dinero, medallas=d[0x1E] | d[0x23] << 8, tiempo=h * 3600 + m * 60 + s)

    def mapa(self):
        return struct.unpack("<I", self.leer(self.b[5], 4))[0]

    def bolas(self):
        d = self.leer(self.b[3] + 432 * 4, 24 * 4)              # bolsillo de Poké Balls
        return sum(n for i, n in struct.iter_unpack("<HH", d) if i)

    def equipo(self, a=None):
        """Lista de Pokémon, o None si ahora mismo no se puede leer entero."""
        r = self.leer(a or self.b[2], 8 + 6 * 0xEC)
        n = struct.unpack_from("<I", r, 4)[0]
        if n > 6:
            return None
        e = [pokemon(r[8 + i * 0xEC:8 + (i + 1) * 0xEC]) for i in range(n)]
        return e if all(e) else None

    def cajas(self):
        r = self.leer(self.b[41], 0x12300)
        if r != self._cajas_crudas:
            c = []
            for i in range(18):
                m = [pokemon(r[i * 0x1000 + j * 0x88:i * 0x1000 + (j + 1) * 0x88], self.curvas) for j in range(30)]
                if False in m:
                    return self._cajas                          # a medio escribir: vale la lectura anterior
                c.append(dict(nombre=texto(r[0x12008 + i * 40:0x12008 + i * 40 + 40]), mons=[x for x in m if x]))
            self._cajas_crudas, self._cajas = r, c
        return self._cajas

    def combate(self):
        """El combate se reconoce porque su estructura apunta a las cajas del PC de esta misma partida."""
        r = self.leer(RAM, TAM)
        for i in _apariciones(r, struct.pack("<I", self.b[41])):
            i -= 0x64
            if i < 0 or i % 4 or i + 0x78 > TAM:
                continue
            clase, ctx = struct.unpack_from("<2I", r, i + 0x2C)
            puestos, (mio, rival) = struct.unpack_from("<I", r, i + 0x44)[0], struct.unpack_from("<2I", r, i + 0x68)
            if puestos not in (2, 4) or not all(RAM <= x < RAM + TAM - 0x4000 for x in (ctx, mio, rival)):
                continue
            mio, rival = self.equipo(mio), self.equipo(rival)
            if mio and rival:
                activos = {struct.unpack_from("<I", r, ctx - RAM + 0x2D40 + n * 0xC0 + 0x68)[0] for n in range(0, puestos, 2)}
                enfrente = struct.unpack_from("<H", r, ctx - RAM + 0x2D40 + 0xC0)[0]
                return dict(clase=clase, mio=mio, rival=rival, enfrente=enfrente if enfrente <= 493 else 0,
                            activos=[m for m in mio if int(m["uid"][:8], 16) in activos])
        return None


FUERA = 20                                              # lecturas seguidas sin combate (un segundo) para dar uno por acabado


class Vigilante:
    """Convierte lecturas sucesivas en sucesos: encuentro, captura, muerte, Pokémon activo, medalla y vuelta atrás."""

    def __init__(self, partida, memoria=None):
        m = memoria or {}
        par = lambda k: tuple(m[k]) if m.get(k) else None
        self.p, self.rival, self.previo, self.pendiente, self.tiempo = partida, par("rival"), par("previo"), par("pendiente"), m.get("tiempo")
        self.muertos, self.usados = set(m.get("muertos", ())), set(m.get("usados", ()))
        # Equipo con el que empezó el último combate, y lecturas que lleva fuera de combate
        self.antes, self.fuera, self.medallas, self.medallas_previas = m.get("antes"), m.get("fuera", FUERA), m.get("medallas"), m.get("medallas_previas")

    def memoria(self):
        """Lo que hay que recordar para seguir en el mismo punto tras un cierre."""
        return dict(muertos=sorted(self.muertos), usados=sorted(self.usados), rival=self.rival, previo=self.previo, pendiente=self.pendiente, tiempo=self.tiempo,
                    antes=self.antes, fuera=self.fuera, medallas=self.medallas, medallas_previas=self.medallas_previas)

    def mirar(self):
        p, sucesos = self.p, []
        j = p.jugador()
        if not j:
            return None, []
        mapa, equipo, c = p.mapa(), p.equipo(), p.combate()
        if mapa > 539 or equipo is None:
            return None, []
        if self.tiempo is not None and j["tiempo"] < self.tiempo:   # el reloj del juego solo retrocede al cargar un estado
            sucesos.append(dict(tipo="atras", mapa=mapa, de=self.tiempo, a=j["tiempo"]))
        self.tiempo = j["tiempo"]
        propios = {m["uid"] for m in equipo}
        # Durante el combate el juego no toca el equipo guardado: ahí siguen los niveles con los que se empezó.
        # La estructura del combate parpadea, así que uno nuevo exige haber estado un rato fuera
        if c:
            if self.fuera >= FUERA or self.antes is None:
                self.antes = [dict(uid=m["uid"], especie=m["especie"], mote=m["mote"], nivel=m["nivel"]) for m in equipo if not m["huevo"]]
            self.fuera = 0
        else:
            self.fuera = min(self.fuera + 1, FUERA)
        if self.medallas is None:
            self.medallas = j["medallas"]
        elif j["medallas"] != self.medallas and j["medallas"] == self.medallas_previas:     # dos lecturas iguales
            nuevas = [i for i in range(16) if j["medallas"] & ~self.medallas & 1 << i]
            if len(nuevas) == 1:
                sucesos.append(dict(tipo="medalla", mapa=mapa, medalla=nuevas[0], equipo=self.antes or []))
            self.medallas = j["medallas"]
        self.medallas_previas = j["medallas"]
        if c:
            r = c["rival"][0]
            visto = (r["uid"], c["clase"])
            # Dos lecturas iguales seguidas: el juego ya ha terminado de preparar el combate
            if visto == self.previo and visto != self.rival:
                self.rival, self.usados = visto, set()
                self.pendiente = (r["uid"], mapa) if not c["clase"] & 1 else None
                sucesos.append(dict(tipo="encuentro", mapa=mapa, mon=r, bolas=p.bolas(), clase=c["clase"]))
            self.previo = visto
            if self.rival == visto and not c["clase"] & 0x2684:  # ni enlace, ni Frente Batalla, ni demostraciones
                for m in c["mio"]:
                    if m["uid"] not in propios or m["huevo"] or not m["ps_max"]:
                        continue
                    if not m["ps"] and m["uid"] not in self.muertos:
                        self.muertos.add(m["uid"])
                        sucesos.append(dict(tipo="muerte", mapa=mapa, mon=m, rival=c["enfrente"]))
                    elif m["ps"]:
                        self.muertos.discard(m["uid"])
                for m in c["activos"]:
                    if m["ps"] and m["uid"] in propios and m["uid"] not in self.usados:
                        self.usados.add(m["uid"])
                        sucesos.append(dict(tipo="activo", mapa=mapa, uid=m["uid"]))
        if self.pendiente:
            u, donde = self.pendiente
            if u in propios or any(m["uid"] == u for k in p.cajas() or () for m in k["mons"]):
                self.pendiente = None
                sucesos.append(dict(tipo="captura", mapa=donde, uid=u))
        return dict(j, medallas=self.medallas, mapa=mapa, bolas=p.bolas(), en_combate=bool(c), equipo=c["mio"] if c and {m["uid"] for m in c["mio"]} == propios else equipo), sucesos

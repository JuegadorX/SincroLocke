"""La partida, sincronizada con el servidor para seguirla en otro dispositivo. La parte del navegador es servidor/web/jugar/nube.js."""
import binascii, gzip, hashlib, io, json, os, struct, threading, time

from .red import Rechazado, SinRed

SAV, MAX_ESTADO = 512 * 1024, 64 * 2**20


def decidir(local, remoto, propio):
    """Con qué partida se empieza. `local`: hay, base, sucio."""
    v = lambda t: remoto["partidas"].get(t, {}).get("version", 0)
    sav, punto, otro = v("sav"), v(propio), v("melonds" if propio == "web" else "web")
    if not remoto["partidas"] or (local["hay"] and remoto["version"] == local["base"]):
        return dict(que="local")
    a, b = (remoto["partidas"].get(t, {}).get("tiempo") for t in ("melonds" if propio == "web" else "web", "sav"))
    casi = punto <= sav and a is not None and b is not None and a - b <= 30     # cerró nada más guardar: no hay nada que perder
    return dict(que="conflicto" if local["hay"] and local["sucio"] else "bajar", punto=punto > sav, sin_guardar=otro > max(sav, punto) and not casi)


def leer_partida(d):
    """(entrenador, segundos jugados) de lo último guardado dentro del juego, o (None, None). El juego guarda dos copias y numera cada una."""
    mejor = (-1, None, None)
    for o in (0, 0x40000):
        b = (d or b"")[o:o + 0xF628]
        if len(b) == 0xF628:
            n, tam, marca, _, suma = struct.unpack_from("<IIIHH", b, 0xF618)
            if (tam, marca) == (0xF628, 0x20060623) and binascii.crc_hqx(b[:0xF618], 0xFFFF) == suma and n > mejor[0]:
                h, m, s = struct.unpack_from("<HBB", b, 0x86)
                mejor = n, struct.unpack_from("<I", b, 0x74)[0], h * 3600 + m * 60 + s
    return mejor[1:]


VENTAJA = 1800


def gana_local(l, r):
    """Se ha jugado en dos sitios sin sincronizar: ¿sigue la de aquí? De cada una: id (entrenador), tiempo jugado y t (cuándo se jugó).
    Manda la más nueva, salvo que sea una partida recién empezada por error: esa no pisa a otra con progreso."""
    a, b = l["tiempo"] or 0, r["tiempo"] or 0
    if l["id"] is None and r["id"] is not None:             # aquí ni siquiera se ha guardado dentro del juego
        return a > b + VENTAJA
    if l["id"] is not None and (r["id"] is None or (l["nunca"] and l["id"] != r["id"])):
        return a + VENTAJA >= b
    return l["t"] >= r["t"]


def leer(ruta):
    try:
        with open(ruta, "rb") as f:
            return f.read()
    except OSError:
        return None


def huella(d):
    return hashlib.sha256(d).hexdigest() if d else None


def empaquetar(ficha, estado):
    j = json.dumps(ficha).encode()
    return struct.pack("<I", len(j)) + j + gzip.compress(estado, 1)


def desempaquetar(d):
    n, = struct.unpack_from("<I", d)
    ficha = json.loads(d[4:4 + n])
    with gzip.GzipFile(fileobj=io.BytesIO(d[4 + n:])) as z:
        estado = z.read(MAX_ESTADO + 1)
    if type(ficha) is not dict or not estado or len(estado) > MAX_ESTADO:
        raise ValueError("El autoguardado del servidor está dañado")
    return ficha, estado


class Nube:
    """Ficheros de la carpeta del locke: locke.sav (partida), locke.ml8 (autoguardado), punto.json (de qué partida es) y sync.json."""

    def __init__(self, srv, locke, ruta_rom, escribir, con_estado=True, usuario=None):
        self.usuario = usuario
        self.srv, self.escribir, self.con_estado, self.sha = srv, escribir, con_estado, locke["final_sha"]
        self.valen = {self.sha, *(locke.get("antes") or "").split(",")}      # también los autoguardados de ROM anteriores compatibles
        self.api, c = f"/api/cliente/lockes/{int(locke['id'])}/partida", os.path.dirname(ruta_rom)
        self.sav, self.ml, self.punto, self.sync = (os.path.join(c, x) for x in ("locke.sav", "locke.ml8", "punto.json", "sync.json"))
        self.turno, self.cortada, self.espera, self.cerrojo = None, False, {}, threading.Lock()

    def abrir(self):
        """Coge el turno y decide con qué partida se sigue."""
        self.mirar_local()
        self.remoto = self.srv.pedir("POST", self.api, {})
        self.turno = self.remoto["turno"]
        return self.resolver()

    def mirar_local(self):
        self.local = dict(base=0, sucio=True)
        try:
            self.local.update(json.loads(leer(self.sync) or b"{}"))
        except ValueError:
            pass
        self.ajena = (self.local.get("usuario") or self.usuario) != self.usuario   # de otra cuenta que juega en este ordenador
        self.local["usuario"] = self.usuario
        if self.ajena:
            self.local = dict(base=0, sucio=False, usuario=self.usuario)
        self.local["hay"] = os.path.exists(self.sav)

    def resolver(self):
        d = decidir(self.local, self.remoto, "melonds")
        if d["que"] == "conflicto":
            p, f, (quien, jugado) = self.remoto["partidas"], self.ficha(), leer_partida(leer(self.sav))
            tiempos = [x["tiempo"] or 0 for x in p.values()]
            sav = self.srv.pedir("GET", self.api + "/sav", binario=True) if "sav" in p else None
            suya = leer_partida(sav)[0]
            aqui = dict(id=quien, tiempo=max(jugado or 0, f["tiempo"] or 0 if f else 0), nunca=not self.local["base"], t=self.local.get("t") or os.stat(self.sav).st_mtime * 1000)
            d = dict(d, que="local" if gana_local(aqui, dict(id=suya, tiempo=max(tiempos), t=max(x["momento"] for x in p.values()) * 1000)) else "bajar", choque=True)
            if d["que"] == "local":
                d["sin_guardar"] = False
                if suya is not None and suya != quien:          # la que pierde también se conserva
                    self.escribir(self.sav + ".servidor", sav)
        elif self.ajena:                                        # la de otra cuenta se aparta, no se continúa
            d = dict(punto=False, sin_guardar=False) | d | dict(que="bajar")
        return d

    def subir_pendiente(self):
        """Al abrir el lanzador: sube lo que este ordenador tenga y el servidor no, sin quitarle el turno a nadie si no hace falta."""
        self.mirar_local()
        if not self.local["hay"] or not self.local["sucio"]:
            return False
        self.remoto = self.srv.pedir("GET", self.api)
        if self.resolver()["que"] != "local":
            return False
        d = self.abrir()
        if d["que"] != "local":
            return False
        self.quedarse(d, "local")
        self.poner_todo()
        return self.subir()

    def poner_todo(self):
        if not os.path.exists(self.sav):                        # partida nueva: aún no hay nada
            return
        t = self.local.get("t") or int(os.stat(self.sav).st_mtime * 1000)
        f = self.ficha()
        self.espera["sav"] = None
        if f:
            self.espera["melonds"] = f["tiempo"]
        self.apuntar(sucio=True, t=t)

    def apuntar(self, **k):
        with self.cerrojo:                                      # lo llaman el hilo que vigila y el que sube
            self.local.update(k)
            self.escribir(self.sync, json.dumps({x: self.local.get(x) for x in ("base", "sucio", "t", "tiempo", "usuario")}).encode())

    def quedarse(self, d, cual):
        """`cual`: "local" o "bajar". Lo que había en este ordenador se conserva con otro nombre."""
        if cual == "local":
            if d["que"] != "local" or d.get("choque"):
                self.apuntar(base=self.remoto["version"], sucio=True)
            return
        p = self.remoto["partidas"]
        sav = self.srv.pedir("GET", self.api + "/sav", binario=True) if "sav" in p else None
        if sav is not None and len(sav) != SAV:
            raise ValueError("La partida del servidor está dañada")
        ficha, estado = desempaquetar(self.srv.pedir("GET", self.api + "/melonds", binario=True)) if d["punto"] and self.con_estado else (None, None)
        for r in (self.sav, self.ml):
            if os.path.exists(r):
                os.replace(r, r + ".anterior")
        if sav:
            self.escribir(self.sav, sav)
        if ficha and ficha.get("sha") in self.valen:
            self.escribir(self.ml, estado)
            self.escribir(self.punto, json.dumps(dict(ficha, sav=huella(sav))).encode())
        self.apuntar(base=self.remoto["version"], sucio=False)

    def ficha(self):
        """La ficha del autoguardado, solo si es de esta ROM y de la partida que hay ahora: si has guardado después, manda la partida."""
        try:
            f = json.loads(leer(self.punto) or b"{}")
        except ValueError:
            return None
        ok = self.con_estado and f and f.get("sha") in self.valen and f.get("sav") == huella(leer(self.sav)) and os.path.exists(self.ml)
        return f if ok else None

    def anotar_punto(self, tiempo, memoria):
        self.escribir(self.punto, json.dumps(dict(sha=self.sha, sav=huella(leer(self.sav)), tiempo=tiempo, memoria=memoria)).encode())
        self.poner("melonds", tiempo)

    def poner(self, tipo, tiempo):
        self.espera[tipo] = tiempo
        self.apuntar(sucio=True, t=int(time.time() * 1000), tiempo=tiempo)

    def subir(self):
        """Sube lo pendiente: primero la partida y luego el autoguardado. Si falla la red, se queda para la próxima."""
        try:
            for tipo in ("sav", "melonds"):
                if tipo not in self.espera or self.cortada:
                    continue
                tiempo = self.espera.pop(tipo)
                try:
                    if tipo == "sav":
                        d = leer(self.sav)
                        d = d if d and len(d) == SAV else None
                        tiempo = leer_partida(d)[1]
                    else:
                        f = self.ficha()
                        d = f and empaquetar(f, leer(self.ml))
                    if not d:
                        continue
                    cab = {"X-Turno": self.turno} | ({"X-Tiempo": str(tiempo)} if tiempo is not None else {})
                    r = self.srv.pedir("PUT", f"{self.api}/{tipo}", cuerpo=d, cabeceras=cab)
                except BaseException:
                    self.espera.setdefault(tipo, tiempo)
                    raise
                self.apuntar(base=r["version"], sucio=bool(self.espera))
            self.apuntar(sucio=bool(self.espera))
            return True
        except SinRed:
            return False
        except Rechazado as e:
            self.cortada = self.cortada or e.codigo == 409
            return False

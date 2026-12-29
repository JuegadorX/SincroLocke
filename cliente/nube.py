"""La partida, sincronizada con el servidor para seguirla en otro dispositivo. La parte del navegador es servidor/web/jugar/nube.js."""
import gzip, hashlib, io, json, os, struct, threading, time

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
    return dict(que="preguntar" if local["hay"] and local["sucio"] else "bajar", punto=punto > sav, sin_guardar=otro > max(sav, punto) and not casi)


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

    def __init__(self, srv, locke, ruta_rom, escribir, con_estado=True):
        self.srv, self.escribir, self.con_estado, self.sha = srv, escribir, con_estado, locke["final_sha"]
        self.api, c = f"/api/cliente/lockes/{int(locke['id'])}/partida", os.path.dirname(ruta_rom)
        self.sav, self.ml, self.punto, self.sync = (os.path.join(c, x) for x in ("locke.sav", "locke.ml8", "punto.json", "sync.json"))
        self.turno, self.cortada, self.espera, self.cerrojo = None, False, {}, threading.Lock()

    def abrir(self):
        """Coge el turno. Devuelve la decisión y lo que hay a cada lado."""
        self.local = dict(base=0, sucio=True)
        try:
            self.local.update(json.loads(leer(self.sync) or b"{}"))
        except ValueError:
            pass
        self.remoto = self.srv.pedir("POST", self.api, {})
        self.turno = self.remoto["turno"]
        self.local["hay"] = os.path.exists(self.sav)
        return decidir(self.local, self.remoto, "melonds")

    def apuntar(self, **k):
        with self.cerrojo:                                      # lo llaman el hilo que vigila y el que sube
            self.local.update(k)
            self.escribir(self.sync, json.dumps({x: self.local.get(x) for x in ("base", "sucio", "t", "tiempo")}).encode())

    def quedarse(self, d, cual):
        """`cual`: "local" o "bajar". Lo que había en este ordenador se conserva con otro nombre."""
        if cual == "local":
            if d["que"] != "local":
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
        if ficha and ficha.get("sha") == self.sha:
            self.escribir(self.ml, estado)
            self.escribir(self.punto, json.dumps(dict(ficha, sav=huella(sav))).encode())
        self.apuntar(base=self.remoto["version"], sucio=False)

    def ficha(self):
        """La ficha del autoguardado, solo si es de esta ROM y de la partida que hay ahora: si has guardado después, manda la partida."""
        try:
            f = json.loads(leer(self.punto) or b"{}")
        except ValueError:
            return None
        ok = self.con_estado and f and f.get("sha") == self.sha and f.get("sav") == huella(leer(self.sav)) and os.path.exists(self.ml)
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

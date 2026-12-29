import hashlib, struct, sys, zlib

import pytest

from cliente import rom
from cliente.parche import ParcheMalo, aplicar
from cliente.nube import Nube, decidir, desempaquetar, empaquetar, huella
from cliente.red import Rechazado, SinRed, normalizar

if sys.platform == "win32":
    from cliente.lector import Vigilante, cifrar, pokemon

    def fabricar(pid=0x12345678, especie=163, ps=10):
        b = [struct.pack("<HHIIBBBB", especie, 0, 7, 8, 70, 15, 0, 7) + bytes(16), struct.pack("<4H", 33, 0, 0, 0) + bytes(22) + struct.pack("<H", 177),
             struct.pack("<11H", 0x132, 0x139, 0xFFFF, *[0] * 8) + bytes(10), bytes(32)]
        from cliente.lector import ORDEN
        o = ORDEN[(pid >> 13 & 31) % 24]
        c = b"".join(b[o.index(i)] for i in range(4))
        suma = sum(struct.unpack("<64H", c)) & 0xFFFF
        p = bytearray(100)
        struct.pack_into("<IBBHH", p, 0, 0, 2, 0, ps, 14)
        return struct.pack("<IHH", pid, 0, suma) + cifrar(c, suma) + cifrar(bytes(p), pid)

    def test_descifrar():
        for pid in range(0, 1 << 18, 1 << 13):
            m = pokemon(fabricar(pid))
            assert (m["especie"], m["mote"], m["nivel"], m["ps"], m["ps_max"], m["lugar"]) == (163, "HO", 2, 10, 14, 177)
        d = bytearray(fabricar())
        d[20] ^= 1
        assert pokemon(bytes(d)) is False and pokemon(bytes(0xEC)) is None

    class Falsa:
        def __init__(self): self.e, self.c, self.k = [], None, []
        t = 0
        def jugador(self): return dict(nombre="A", entrenador=1, dinero=0, medallas=0, tiempo=self.t)
        def mapa(self): return 33
        def bolas(self): return 5
        def equipo(self): return self.e
        def cajas(self): return self.k
        def combate(self): return self.c

    def test_vigilante():
        mio, riv = pokemon(fabricar(1, 152)), pokemon(fabricar(2))
        p = Falsa()
        p.e = [mio]
        v = Vigilante(p)
        tipos = lambda: [s["tipo"] for s in v.mirar()[1]]
        assert tipos() == []
        p.c = dict(clase=0, mio=[mio], rival=[riv], activos=[mio], enfrente=163)
        assert [tipos(), tipos(), tipos()] == [[], ["encuentro", "activo"], []]
        p.c = dict(p.c, mio=[dict(mio, ps=0)])
        assert [tipos(), tipos()] == [["muerte"], []]
        p.c, p.k = None, [dict(mons=[riv])]
        assert [tipos(), tipos()] == [["captura"], []]
        p.t = 50
        assert tipos() == []
        p.t = 49
        assert [tipos(), tipos()] == [["atras"], []]


def test_parche_malicioso():
    base = b"abcdefgh" * 100
    sha = lambda d: hashlib.sha256(d).hexdigest()
    def hacer(ops, lit=b""):
        return b"SLKP1\n" + zlib.compress(struct.pack("<I", len(ops)) + b"".join(struct.pack("<3I", *o) for o in ops) + lit, wbits=31)
    bueno = hacer([(8, 16, 3)], b"XYZ")
    fin = base[8:24] + b"XYZ"
    assert aplicar(base, bueno, sha(base), sha(fin), len(fin)) == fin
    for p, t in ((hacer([(790, 100, 0)]), 100), (hacer([(0, 0, 50)], b"x"), 50), (hacer([(0, 800, 0)] * 50), 800), (bueno[:-9], 19), (b"", 1),
                 (b"SLKP1\n" + zlib.compress(struct.pack("<I", 2**31), wbits=31), 10)):
        with pytest.raises(ParcheMalo):
            aplicar(base, p, sha(base), sha(fin), t)
    with pytest.raises(ParcheMalo):
        aplicar(base + b"!", bueno, sha(base), sha(fin), len(fin))


def test_direccion():
    assert normalizar("pi.red.ts.net/") == "https://pi.red.ts.net"
    for u in ("http://pi.red.ts.net", "https://a@b.c", "file:///x", "https://a.b/x", ""):
        with pytest.raises(ValueError):
            normalizar(u)


def test_experiencia():
    assert [t[100] for t in rom.TABLA] == [1000000, 600000, 1640000, 1059860, 800000, 1250000]
    assert (rom.nivel(3, 134), rom.nivel(3, 135)) == (4, 5)


def remoto(version=0, **p):
    return dict(version=version, turno="0" * 32, partidas={k: dict(version=x, tiempo=1, momento=1) for k, x in p.items()})


def test_con_que_partida_se_empieza():
    l = lambda hay=True, base=0, sucio=False: dict(hay=hay, base=base, sucio=sucio)
    assert decidir(l(), remoto(), "melonds") == dict(que="local")
    assert decidir(l(base=4, sucio=True), remoto(4, sav=1, melonds=4), "melonds") == dict(que="local")
    assert decidir(l(False), remoto(4, sav=3, melonds=4), "melonds") == dict(que="bajar", punto=True, sin_guardar=False)
    assert decidir(l(base=2), remoto(5, sav=5, melonds=4), "melonds") == dict(que="bajar", punto=False, sin_guardar=False)
    assert decidir(l(base=2), remoto(5, sav=1, melonds=2, web=5), "melonds") == dict(que="bajar", punto=True, sin_guardar=True)
    r = remoto(5, sav=4, web=5)                             # guardó en el juego y cerró a los pocos segundos: se sigue sin preguntar
    r["partidas"]["web"]["tiempo"] = 31
    assert not decidir(l(base=2), r, "melonds")["sin_guardar"]
    r["partidas"]["web"]["tiempo"] = 32
    assert decidir(l(base=2), r, "melonds")["sin_guardar"]
    assert decidir(l(base=2, sucio=True), remoto(5, sav=5), "melonds") == dict(que="preguntar", punto=False, sin_guardar=False)


class SrvFalso:
    def __init__(self):
        self.p, self.version, self.turno, self.caido = {}, 0, 0, False

    def pedir(self, metodo, ruta, datos=None, binario=False, cuerpo=None, cabeceras=()):
        if self.caido:
            raise SinRed("caído")
        tipo = ruta.rsplit("/", 1)[1]
        if metodo == "POST":
            self.turno += 1
            return dict(version=self.version, turno=str(self.turno), partidas={k: dict(version=x[0], tiempo=x[2], momento=1) for k, x in self.p.items()})
        if metodo == "GET":
            return self.p[tipo][1]
        if cabeceras["X-Turno"] != str(self.turno):
            raise Rechazado(409, "otro sitio")
        self.version += 1
        self.p[tipo] = (self.version, cuerpo, int(cabeceras["X-Tiempo"]))
        return dict(version=self.version)


def test_la_partida_viaja_entre_ordenadores(tmp_path):
    srv = SrvFalso()

    def escribir(ruta, d):
        with open(ruta, "wb") as f:
            f.write(d)

    def pc(nombre):
        c = tmp_path / nombre
        c.mkdir(exist_ok=True)
        n = Nube(srv, dict(id=1, final_sha="f" * 64), str(c / "locke.nds"), escribir)
        return c, n
    c1, n1 = pc("uno")
    s1, s2 = bytes(512 * 1024), b"\1" * 512 * 1024
    (c1 / "locke.sav").write_bytes(s1)                      # quien ya jugaba antes de que existiera esto
    d = n1.abrir()
    assert d == dict(que="local") and n1.local["sucio"]
    n1.quedarse(d, "local")
    (c1 / "locke.ml8").write_bytes(b"estado 1")
    n1.poner("sav", 100)
    n1.anotar_punto(160, dict(muertos=["a"]))
    srv.caido = True
    assert not n1.subir() and set(n1.espera) == {"sav", "melonds"} and n1.local["sucio"]
    srv.caido = False
    assert n1.subir() and not n1.local["sucio"] and n1.local["base"] == srv.version == 2

    c2, n2 = pc("dos")
    d = n2.abrir()
    n2.quedarse(d, d["que"])
    assert (c2 / "locke.sav").read_bytes() == s1 and (c2 / "locke.ml8").read_bytes() == b"estado 1"
    assert n2.ficha()["tiempo"] == 160 and n2.ficha()["memoria"] == dict(muertos=["a"])
    n1.poner("sav", 170)                                    # el primero sigue abierto: ya no puede escribir
    assert not n1.subir() and n1.cortada
    (c2 / "locke.sav").write_bytes(s2)                      # guarda en el juego: el punto anterior ya no vale
    assert n2.ficha() is None
    n2.poner("sav", 200)
    n2.poner("melonds", 200)
    assert n2.subir() and not n2.espera and srv.version == 3

    c1, n1 = pc("uno")
    d = n1.abrir()
    assert d == dict(que="preguntar", punto=False, sin_guardar=False)
    n1.quedarse(d, "bajar")
    assert (c1 / "locke.sav").read_bytes() == s2 and (c1 / "locke.sav.anterior").read_bytes() == s1 and not (c1 / "locke.ml8").exists() and n1.ficha() is None
    assert pc("uno")[1].abrir() == dict(que="local")


def test_autoguardado_del_servidor():
    f, e = dict(sha="a", tiempo=3), b"x" * 5000
    assert desempaquetar(empaquetar(f, e)) == (f, e)
    with pytest.raises(ValueError):
        desempaquetar(empaquetar([], e))
    assert huella(b"") is None

import binascii, hashlib, json, struct, sys, time, zlib

import pytest

from cliente import rom
from cliente.parche import ParcheMalo, aplicar
from cliente.nube import Nube, decidir, desempaquetar, empaquetar, gana_local, huella, leer_partida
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
        t = m = 0
        def jugador(self): return dict(nombre="A", entrenador=1, dinero=0, medallas=self.m, tiempo=self.t)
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

    def test_medalla_con_el_equipo_de_antes_del_combate():
        a, riv = pokemon(fabricar(1, 152)), pokemon(fabricar(2))
        p = Falsa()
        p.e = [dict(a, nivel=13), dict(a, uid="000000ff", huevo=True)]
        v = Vigilante(p)
        def pasa(n=1):
            return [s for _ in range(n) for s in v.mirar()[1] if s["tipo"] == "medalla"]
        pasa(30)
        pelea = dict(clase=1, mio=[a], rival=[riv], activos=[a], enfrente=163)
        p.c = pelea
        pasa(30)
        p.e = [dict(a, nivel=15)]                                   # el juego apunta la subida un instante antes de cerrar el combate
        for c in (pelea, None, pelea, None):                        # y la estructura del combate parpadea
            p.c = c
            assert pasa() == []
        pasa(10)
        v = Vigilante(p, json.loads(json.dumps(v.memoria())))       # se cierra y se sigue justo antes de recibir la medalla
        p.m = 1
        e = v.mirar()
        assert e[0]["medallas"] == 0 and e[1] == []
        s = pasa()
        assert [(x["medalla"], [m["nivel"] for m in x["equipo"]]) for x in s] == [(0, [13])] and pasa(5) == []
        pasa(20)
        p.c = pelea                                                 # otro combate: ahora sí cuentan los niveles nuevos
        pasa(3)
        p.c, p.m = None, 3
        assert [[m["nivel"] for m in x["equipo"]] for x in pasa(3)] == [[15]]
        p.m = 0xFF                                                  # varias de golpe: es otra partida cargada, no un combate
        assert pasa(3) == []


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
    assert decidir(l(base=2, sucio=True), remoto(5, sav=5), "melonds") == dict(que="conflicto", punto=False, sin_guardar=False)


def partida(entrenador=7, tiempo=60, numero=1, hueco=0):
    """Un .sav como los que escribe HeartGold, con lo justo para reconocerlo."""
    b = bytearray(0xF628)
    struct.pack_into("<IHBB", b, 0x74, entrenador, 0, 0, 0)
    struct.pack_into("<HBB", b, 0x86, tiempo // 3600, tiempo // 60 % 60, tiempo % 60)
    struct.pack_into("<IIIHH", b, 0xF618, numero, 0xF628, 0x20060623, 0, binascii.crc_hqx(bytes(b[:0xF618]), 0xFFFF))
    d = bytearray(b"\xff" * 512 * 1024)
    d[hueco:hueco + len(b)] = b
    return bytes(d)


def test_lee_lo_guardado_dentro_del_juego():
    assert leer_partida(partida(9, 3725)) == (9, 3725) and leer_partida(None) == leer_partida(b"\xff" * 512 * 1024) == (None, None)
    d = bytearray(partida(9, 100, 4))
    d[0x40000:0x40000 + 0xF628] = partida(9, 200, 5)[:0xF628]
    assert leer_partida(bytes(d)) == (9, 200)
    d[0x40000 + 0x500] ^= 1                                 # a medio escribir: vale la copia anterior
    assert leer_partida(bytes(d)) == (9, 100)


def test_gana_la_mas_nueva_pero_no_una_empezada_por_error():
    p = lambda id=1, tiempo=401, t=100, nunca=False: dict(id=id, tiempo=tiempo, t=t, nunca=nunca)
    assert gana_local(p(t=200), p(t=100)) and not gana_local(p(t=100), p(t=200))
    assert gana_local(p(nunca=True, t=1), p(None, 900, 200))            # la del lanzador, contra una nueva del navegador sin guardar
    assert gana_local(p(nunca=True, t=1), p(2, 900, 200))               # ... o recién guardada
    assert not gana_local(p(nunca=True, t=1), p(2, 36000, 200))         # pero no contra una de diez horas
    assert not gana_local(p(None, 900, 200), p(1, 401, 100)) and gana_local(p(None, 9000, 1), p(1, 401, 100))
    assert gana_local(p(2, t=200), p(1, 90000, 100))                    # ha vuelto a empezar a propósito


class SrvFalso:
    def __init__(self):
        self.p, self.version, self.turno, self.caido = {}, 0, 0, False

    def pedir(self, metodo, ruta, datos=None, binario=False, cuerpo=None, cabeceras=()):
        if self.caido:
            raise SinRed("caído")
        tipo = ruta.rsplit("/", 1)[1]
        if tipo == "partida":
            self.miradas = getattr(self, "miradas", 0) + (metodo == "GET")
            self.turno += metodo == "POST"
            return dict(version=self.version, turno=str(self.turno), partidas={k: dict(version=x[0], tiempo=x[2], momento=x[3]) for k, x in self.p.items()})
        if metodo == "GET":
            return self.p[tipo][1]
        if cabeceras["X-Turno"] != str(self.turno):
            raise Rechazado(409, "otro sitio")
        self.version += 1
        self.p[tipo] = (self.version, cuerpo, int(cabeceras["X-Tiempo"]), getattr(self, "hora", None) or time.time())
        return dict(version=self.version)


def test_la_partida_viaja_entre_ordenadores(tmp_path):
    srv = SrvFalso()

    def escribir(ruta, d):
        with open(ruta, "wb") as f:
            f.write(d)

    def pc(nombre):
        c = tmp_path / nombre
        c.mkdir(exist_ok=True)
        n = Nube(srv, dict(id=1, final_sha="f" * 64), str(c / "locke.nds"), escribir, usuario="ana")
        return c, n
    c1, n1 = pc("uno")
    s1, s2 = partida(7, 100), partida(7, 200, 2)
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
    srv.p["sav"] = (*srv.p["sav"][:3], time.time() + 5)
    d = n1.abrir()                                          # las dos tienen algo sin sincronizar: sigue la más nueva, sin preguntar
    assert d == dict(que="bajar", punto=False, sin_guardar=False, choque=True)
    n1.quedarse(d, d["que"])
    assert (c1 / "locke.sav").read_bytes() == s2 and (c1 / "locke.sav.anterior").read_bytes() == s1 and not (c1 / "locke.ml8").exists() and n1.ficha() is None
    assert pc("uno")[1].abrir() == dict(que="local")


def test_autoguardado_del_servidor():
    f, e = dict(sha="a", tiempo=3), b"x" * 5000
    assert desempaquetar(empaquetar(f, e)) == (f, e)
    with pytest.raises(ValueError):
        desempaquetar(empaquetar([], e))
    assert huella(b"") is None


def test_al_abrir_el_lanzador_se_sube_lo_que_falta(tmp_path, monkeypatch):
    from cliente import nucleo
    srv, rom = SrvFalso(), b"rom de ana"
    l = dict(id=3, nombre="Prueba", final_sha=huella(rom))
    c = tmp_path / "lockes" / "3"
    c.mkdir(parents=True)
    (c / "locke.nds").write_bytes(rom)
    (c / "locke.sav").write_bytes(partida(7, 401))
    monkeypatch.setattr(nucleo, "CARPETA", [str(tmp_path / "lockes")])
    srv.p["web"], srv.version = (2, b"nueva por error", 500, time.time()), 2       # ya se había empezado otra en el navegador
    assert nucleo.subir_partidas(srv, [dict(l, final_sha=huella(b"otra"))], None, "ana") == []
    assert nucleo.subir_partidas(srv, [l], None, "ana") == ["Prueba"]
    assert srv.p["sav"][0] == 3 and leer_partida(srv.p["sav"][1]) == (7, 401) and srv.p["sav"][2] == 401
    turno = srv.turno
    assert nucleo.subir_partidas(srv, [l], None, "ana") == [] and srv.turno == turno      # al día: no le quita el turno a nadie
    assert nucleo.subir_partidas(srv, [l], None, "luis") == []                             # otra cuenta en el mismo ordenador
    n = Nube(SrvFalso(), l, str(c / "locke.nds"), nucleo.escribir, usuario="luis")
    d = n.abrir()
    n.quedarse(d, d["que"])
    assert not (c / "locke.sav").exists() and leer_partida((c / "locke.sav.anterior").read_bytes()) == (7, 401)


def test_encuentra_la_carpeta_y_los_archivos(tmp_path, monkeypatch):
    from cliente import nucleo
    nuevo, viejo = tmp_path / "Descargas", tmp_path / "Juegos"
    (viejo / "lockes" / "1").mkdir(parents=True)
    nuevo.mkdir()
    (viejo / "lockes" / "1" / "locke.sav").write_bytes(b"x")
    (viejo / "melonDS.exe").write_bytes(b"x")
    (viejo / "otra.nds").write_bytes(b"otra")
    (viejo / "original.nds").write_bytes(b"buena")
    monkeypatch.setattr(nucleo, "CARPETA", [None])
    monkeypatch.setattr(nucleo, "_sitios", lambda a: [str(nuevo), str(viejo)])
    a = {}
    nucleo.buscar_carpeta(a)
    assert nucleo.carpeta_lockes() == a["lockes"] == str(viejo / "lockes")
    assert nucleo.buscar_archivos(a, huella(b"buena")) == dict(melonds=str(viejo / "melonDS.exe"), original=str(viejo / "original.nds"))

import hashlib, struct, sys, zlib

import pytest

from cliente import rom
from cliente.parche import ParcheMalo, aplicar
from cliente.red import normalizar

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

"""La página para jugar lleva su propio lector en JavaScript: aquí se comprueba que ve lo mismo que el del lanzador."""
import base64, json, os, random, shutil, struct, subprocess, sys

import pytest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "servidor", "web", "jugar")
pytestmark = pytest.mark.skipif(sys.platform != "win32" or not shutil.which("node"), reason="necesita Windows y Node")

GUION = """
import { readFileSync } from "node:fs";
const { Partida, Vigilante, nivel } = await import(process.argv[1]);
const fotos = process.argv.slice(2).map(f => new Uint8Array(readFileSync(f))), curva = Array.from({ length: 494 }, (_, i) => i % 7);
let n = 0, v = null;
const p = new Partida(() => fotos[n], curva), sal = [];
for (; n < fotos.length; n++) {
  if (!p.viva()) throw Error("no viva");
  v = new Vigilante(p, v && JSON.parse(JSON.stringify(v.memoria())));   // como tras cerrar y volver a abrir
  sal.push([...v.mirar(), p.cajas()]);
}
const exp = []; for (let c = 0; c < 7; c++) for (let e = 0; e < 1700000; e += 9973) exp.push(nivel(c, e));
console.log(JSON.stringify({ sal, exp }));
"""


def mon(az, pid=None, especie=None, ps=None, corto=False):
    from cliente.lector import ORDEN, cifrar
    pid = az.getrandbits(32) if pid is None else pid
    especie = especie or az.randint(1, 493)
    letras = [az.randint(0x100, 0x1E0) for _ in range(az.randint(0, 10))] + [0xFFFF]
    a = struct.pack("<HHIIBBBB6B", especie, az.randint(0, 500), az.getrandbits(32), az.randint(0, 1250000), az.randint(0, 255), az.randint(0, 123), 0, 7, *az.randbytes(6)) + bytes(10)
    b = struct.pack("<4H", *(az.choice((0, az.randint(1, 467))) for _ in range(4))) + bytes(8) + struct.pack("<I", az.getrandbits(32) & (0xFFFFFFFF if corto else 0xBFFFFFFF)) + bytes(4) + bytes([az.randint(0, 255)]) + bytes(5) + struct.pack("<H", az.randint(0, 300))
    bloques = [a, b, struct.pack("<16H", *(letras + [0] * 16)[:16]), az.randbytes(32)]
    o = ORDEN[(pid >> 13 & 31) % 24]
    c = b"".join(bloques[o.index(i)] for i in range(4))
    suma = sum(struct.unpack("<64H", c)) & 0xFFFF
    r = struct.pack("<IHH", pid, 0, suma) + cifrar(c, suma)
    if corto:
        return r
    p = bytearray(100)
    maximo = az.randint(1, 700)
    struct.pack_into("<IBBHH", p, 0, az.getrandbits(8), az.randint(1, 100), 0, az.randint(1, maximo) if ps is None else ps, maximo)
    return r + cifrar(bytes(p), pid)


def equipo(mons):
    return struct.pack("<II", 6, len(mons)) + b"".join(mons)


class Consola:
    """Memoria de mentira con la misma disposición que la del juego."""
    TABLA = 0x60000

    def __init__(self, az):
        self.r = bytearray(0x400000)
        self.r[0x3FFE00:0x3FFE0F] = b"POKEMON HG\0\0IPK"
        tam = [0x100] * 42
        tam[1], tam[2], tam[3], tam[41] = 0x30, 8 + 6 * 0xEC, 0x800, 0x12300
        self.base, desde = [], 0x60
        for n in range(42):
            d = 0x60 if n == 1 else desde if n else 0
            struct.pack_into("<4I", self.r, self.TABLA + 16 * n, n, tam[n], d, 0)
            self.base.append(self.TABLA - 0x23014 + 0x10 + d)
            desde = d + tam[n] if n else 0x60
        self.pon(1, 4, struct.pack("<5H", 0x12B, 0x145, 0x146, 0xFFFF, 0))
        self.pon(1, 0x14, struct.pack("<II", 77, 3000))
        self.reloj(1000)
        self.pon(3, 432 * 4, struct.pack("<4H", 4, 7, 3, 2))
        self.pon(5, 0, struct.pack("<I", 33))
        for i in range(18):
            for j in range(30):
                if az.random() < .3:
                    self.pon(41, i * 0x1000 + j * 0x88, mon(az, corto=True))
            self.pon(41, 0x12008 + i * 40, struct.pack("<4H", 0x12B, 0x121 + i % 10, 0xFFFF, 0))

    def pon(self, bloque, a, d):
        a += self.base[bloque]
        self.r[a:a + len(d)] = d

    def reloj(self, t):
        self.pon(1, 0x26, struct.pack("<HBB", t // 3600, t // 60 % 60, t % 60))

    def combate(self, mio, rival, clase=0, activo=None):
        e, ctx, a, b, ram = 0x200000, 0x210000, 0x220000, 0x230000, 0x02000000
        self.r[a:a + 8 + 0xEC * len(mio)] = equipo(mio)
        self.r[b:b + 8 + 0xEC * len(rival)] = equipo(rival)
        struct.pack_into("<2I", self.r, e + 0x2C, clase, ram + ctx)
        struct.pack_into("<I", self.r, e + 0x44, 2)
        struct.pack_into("<2I", self.r, e + 0x68, ram + a, ram + b)
        struct.pack_into("<I", self.r, e + 0x64, ram + self.base[41])
        self.r[ctx + 0x2D40 + 0x68:ctx + 0x2D40 + 0x6C] = (activo or mio[0])[:4]
        struct.pack_into("<H", self.r, ctx + 0x2D40 + 0xC0, 163)

    def fin(self):
        self.r[0x200000:0x200100] = bytes(0x100)


@pytest.mark.parametrize("semilla", range(3))
def test_los_dos_lectores_ven_lo_mismo(tmp_path, semilla):
    from cliente import rom
    from cliente.lector import Partida, Vigilante
    az = random.Random(semilla)
    c, fotos = Consola(az), []
    foto = lambda: fotos.append(bytes(c.r))
    pids = [az.getrandbits(32) for _ in range(3)]
    mios = [mon(az, p, 100 + i) for i, p in enumerate(pids)]
    salvaje, otro = mon(az, 5), mon(az, 6)
    c.pon(2, 0, equipo(mios)); foto()
    c.combate(mios, [salvaje]); foto(); foto(); foto()
    c.combate([mon(az, pids[0], 100, ps=0)] + mios[1:], [salvaje], activo=mios[1]); foto(); foto()
    c.fin(); c.pon(2, 0, equipo(mios + [salvaje])); c.reloj(1100); foto()
    c.combate(mios, [otro], clase=1); foto(); foto()
    c.fin(); c.pon(1, 0x1E, b"\x04"); foto(); foto()                # gana una medalla
    c.reloj(900); foto()
    c.pon(2, 4, b"\x09"); foto()

    class Memoria:
        def leer(self, a, n): return self.r[a:a + n]
        def regiones(self): yield 0, len(self.r)
    m = Memoria()
    m.r = fotos[0]
    p = Partida(m, [i % 7 for i in range(494)])
    v, espero = Vigilante(p), []
    for m.r in fotos:
        espero.append([*v.mirar(), p.cajas()])
    tipos = [s["tipo"] for e in espero for s in e[1]]
    assert tipos == ["encuentro", "activo", "muerte", "activo", "captura", "encuentro", "activo", "medalla", "atras"]
    assert len(next(s for e in espero for s in e[1] if s["tipo"] == "medalla")["equipo"]) in (3, 4)
    rutas = []
    for i, f in enumerate(fotos):
        rutas.append(str(tmp_path / f"{i}.bin"))
        with open(rutas[-1], "wb") as g:
            g.write(f)
    r = subprocess.run(["node", "--input-type=module", "-e", GUION, "file:///" + os.path.join(WEB, "lector.js").replace("\\", "/"), *rutas],
                       capture_output=True, text=True, encoding="utf8", timeout=60)
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    assert d["sal"] == json.loads(json.dumps(espero))
    assert d["exp"] == [rom.nivel(c, e) for c in range(7) for e in range(0, 1700000, 9973)]


def test_deciden_lo_mismo_con_que_partida_empezar():
    from cliente.nube import decidir
    casos = [(dict(hay=h, base=b, sucio=s), dict(version=4, partidas={k: dict(version=x, tiempo=r and r.get(k)) for k, x in p.items()}), t)
             for r in (None, dict(sav=100, web=130, melonds=131), dict(sav=100, web=500), dict(web=5, melonds=5))
             for h in (True, False) for b in (0, 4) for s in (True, False) for t in ("web", "melonds")
             for p in ({}, dict(sav=4), dict(sav=2, web=4), dict(sav=3, web=2, melonds=4), dict(web=4, melonds=3), dict(sav=4, web=3))]
    guion = "import { readFileSync } from 'fs'; const { decidir } = await import(process.argv[1]); console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(c => decidir(...c))));"
    r = subprocess.run(["node", "--input-type=module", "-e", guion, "file:///" + os.path.join(WEB, "nube.js").replace("\\", "/")],
                       input=json.dumps(casos),
                       capture_output=True, text=True, encoding="utf8", timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [decidir(*c) for c in casos]


def test_el_emulador_no_lleva_rutas_de_quien_lo_compila():
    for f in ("ds.wasm", "ds.js"):
        with open(os.path.join(WEB, "emu", f), "rb") as g:
            d = g.read().lower().replace(b"/home/web_user", b"")      # la carpeta ficticia de Emscripten
        assert not any(x in d for x in (b":/users/", b":\\users\\", b"/home/", b"scratchpad")), f


def test_eligen_igual_la_partida_que_gana():
    from cliente.nube import gana_local, leer_partida
    from test_cliente import partida
    casos = [(dict(id=a, tiempo=x, t=t, nunca=n), dict(id=b, tiempo=y, t=50)) for a in (None, 1, 2) for b in (None, 1) for x in (None, 400, 9000)
             for y in (0, 900, 2200, 90000) for t in (49, 50, 51) for n in (True, False)]
    guion = """import { readFileSync } from 'fs'; const { ganaLocal, leerPartida } = await import(process.argv[1]); const x = JSON.parse(readFileSync(0, 'utf8'));
      console.log(JSON.stringify([x.casos.map(c => ganaLocal(...c)), x.savs.map(s => { const r = leerPartida(new Uint8Array(Buffer.from(s, 'base64'))); return [r.id, r.tiempo]; })]));"""
    rota = bytearray(partida(5, 77))
    rota[9] ^= 1
    savs = [partida(3000000000, 3725, 2, 0x40000), partida(5, 77), bytes(rota), b"\xff" * 524288]
    r = subprocess.run(["node", "--input-type=module", "-e", guion, "file:///" + os.path.join(WEB, "nube.js").replace("\\", "/")], capture_output=True, text=True, encoding="utf8", timeout=60,
                       input=json.dumps(dict(casos=casos, savs=[base64.b64encode(s).decode() for s in savs])))
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [[gana_local(*c) for c in casos], [list(leer_partida(s)) for s in savs]]


RECORTADA = """
const { default: DS } = await import(process.argv[1]);
const M = await DS({ print() {}, printErr() {} }), rom = new Uint8Array(0x81E0), v = new DataView(rom.buffer);
[[0x20, 0x4000], [0x24, 0x2000000], [0x28, 0x2000000], [0x2C, 0x200], [0x30, 0x8000], [0x34, 0x2380000], [0x38, 0x2380000], [0x3C, 0x200]].forEach(([a, x]) => v.setUint32(a, x, true));
rom.set(new TextEncoder().encode("PRUEBA\\0\\0\\0\\0\\0\\0IPKS01")); v.setUint32(0x4000, 0xE7FFDEFF, true); v.setUint32(0x4004, 0xE7FFDEFF, true);
rom.fill(7, 0x8000);
M.HEAPU8.set(rom, M._memoria_rom(rom.length));
if (M._arrancar(48000)) throw Error("no arranca");
const r = M._memoria_ram() + 0x380000;
console.log(JSON.stringify([...M.HEAPU8.subarray(r + 0x1DC, r + 0x200)]));
"""


def test_leer_pasado_el_final_de_la_rom():
    """El randomizador recorta la ROM y el juego lee en bloques de 512 bytes: lo que falta es 0xFF, no un cierre."""
    ds = "file:///" + os.path.join(WEB, "emu", "ds.js").replace("\\", "/")
    r = subprocess.run(["node", "--input-type=module", "-e", RECORTADA, ds], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-600:]
    assert json.loads(r.stdout) == [7] * 4 + [0xFF] * 32

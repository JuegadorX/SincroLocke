"""La app para jugar, con Node: que lee bien la memoria del juego, que cuenta los sucesos que son y que elige bien la partida."""
import base64, binascii, json, os, random, shutil, struct, subprocess, zlib

import pytest

import lector

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "servidor", "web", "jugar")
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="necesita Node")


def node(guion, modulo, *args, entrada=None):
    """Lo que imprime en JSON un guion que recibe la dirección de uno de los módulos de la app."""
    r = subprocess.run(["node", "--input-type=module", "-e", guion, "file:///" + os.path.join(WEB, *modulo.split("/")).replace("\\", "/").lstrip("/"), *args],
                       input=json.dumps(entrada), capture_output=True, text=True, encoding="utf8", timeout=60)
    assert r.returncode == 0, r.stderr[-900:]
    return json.loads(r.stdout)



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
    pid = az.getrandbits(32) if pid is None else pid
    especie = especie or az.randint(1, 493)
    letras = [az.randint(0x100, 0x1E0) for _ in range(az.randint(0, 10))] + [0xFFFF]
    a = struct.pack("<HHIIBBBB6B", especie, az.randint(0, 500), az.getrandbits(32), az.randint(0, 1250000), az.randint(0, 255), az.randint(0, 123), 0, 7, *az.randbytes(6)) + az.randbytes(6) + bytes(4)
    b = struct.pack("<4H", *(az.choice((0, az.randint(1, 467))) for _ in range(4))) + bytes(8) + struct.pack("<I", az.getrandbits(32) & (0xFFFFFFFF if corto else 0xBFFFFFFF)) + bytes(4) + bytes([az.randint(0, 255)]) + bytes(5) + struct.pack("<H", az.randint(0, 300))
    bloques = [a, b, struct.pack("<16H", *(letras + [0] * 16)[:16]), az.randbytes(32)]
    o = lector.ORDEN[(pid >> 13 & 31) % 24]
    c = b"".join(bloques[o.index(i)] for i in range(4))
    suma = sum(struct.unpack("<64H", c)) & 0xFFFF
    r = struct.pack("<IHH", pid, 0, suma) + lector.cifrar(c, suma)
    if corto:
        return r
    p = bytearray(100)
    maximo = az.randint(1, 700)
    struct.pack_into("<IBBHH", p, 0, az.getrandbits(8), az.randint(1, 100), 0, az.randint(1, maximo) if ps is None else ps, maximo)
    return r + lector.cifrar(bytes(p), pid)


def equipo(mons):
    return struct.pack("<II", 6, len(mons)) + b"".join(mons)


class Consola:
    """Memoria de mentira con la misma disposición que la del juego."""
    TABLA = 0x60000

    def __init__(self, az):
        self.r = bytearray(0x400000)
        self.r[0x3FFE00:0x3FFE0F] = b"POKEMON HG\0\0IPK"
        tam = [0x100] * 42
        tam[1], tam[2], tam[3], tam[4], tam[41] = 0x30, 8 + 6 * 0xEC, 0x800, 0x44C, 0x12300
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
    c.fin(); foto(); c.pon(4, 0x2E0 + (0xA4 >> 3), bytes([1 << (0xA4 & 7)])); c.combate(mios, [mon(az, 7)]); foto(); foto()        # un Pokémon de evento
    c.pon(4, 0x2E0 + (0xA4 >> 3), b"\0")
    c.fin(); c.pon(1, 0x1E, b"\x04"); foto(); foto()                # gana una medalla
    c.reloj(900); foto()
    c.pon(2, 4, b"\x09"); foto()

    class Memoria:
        def leer(self, a, n): return self.r[a:a + n]
        def regiones(self): yield 0, len(self.r)
    m = Memoria()
    m.r = fotos[0]
    p = lector.Partida(m, [i % 7 for i in range(494)])
    v, espero = lector.Vigilante(p), []
    for m.r in fotos:
        espero.append([*v.mirar(), p.cajas()])
    tipos = [s["tipo"] for e in espero for s in e[1]]
    assert tipos == ["encuentro", "activo", "muerte", "activo", "captura", "encuentro", "activo", "encuentro", "activo", "medalla", "atras"]
    assert [s["evento"] for e in espero for s in e[1] if s["tipo"] == "encuentro"] == [False, False, True]
    assert len(next(s for e in espero for s in e[1] if s["tipo"] == "medalla")["equipo"]) in (3, 4)
    rutas = []
    for i, f in enumerate(fotos):
        rutas.append(str(tmp_path / f"{i}.bin"))
        with open(rutas[-1], "wb") as g:
            g.write(f)
    d = node(GUION, "lector.js", *rutas)
    assert d["sal"] == json.loads(json.dumps(espero))
    assert d["exp"] == [lector.nivel(c, e) for c in range(7) for e in range(0, 1700000, 9973)]


def test_lee_un_pokemon_conocido():
    a = struct.pack("<HHIIBBBB", 163, 0, 7, 8, 70, 15, 0, 7) + bytes(7) + b"\x4d" + bytes(8)             # 70 de amistad y 77 de belleza
    bloques = [a, struct.pack("<4H", 33, 0, 0, 0) + bytes(20) + struct.pack("<2H", 2014, 177), struct.pack("<11H", 0x132, 0x139, 0xFFFF, *[0] * 8) + bytes(10), bytes(32)]
    casos = []
    for pid in range(0, 1 << 18, 1 << 13):
        o = lector.ORDEN[(pid >> 13 & 31) % 24]
        c = b"".join(bloques[o.index(i)] for i in range(4))
        suma = sum(struct.unpack("<64H", c)) & 0xFFFF
        p = bytearray(100)
        struct.pack_into("<IBBHH", p, 0, 0, 2, 0, 10, 14)
        casos.append(struct.pack("<IHH", pid, 0, suma) + lector.cifrar(c, suma) + lector.cifrar(bytes(p), pid))
    casos += [casos[0][:20] + bytes([casos[0][20] ^ 1]) + casos[0][21:], bytes(0xEC)]
    guion = """import { readFileSync } from "fs"; const { pokemon } = await import(process.argv[1]);
      console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(x => { const m = pokemon(new Uint8Array(Buffer.from(x, "base64"))); return m && [m.especie, m.mote, m.nivel, m.ps, m.ps_max, m.lugar, m.origen, m.amistad, m.belleza]; })));"""
    assert node(guion, "lector.js", entrada=[base64.b64encode(x).decode() for x in casos]) == [[163, "HO", 2, 10, 14, 177, 2014, 70, 77]] * 32 + [False, None]
    assert [t[100] for t in lector.TABLA] == [1000000, 600000, 1640000, 1059860, 800000, 1250000] and (lector.nivel(3, 134), lector.nivel(3, 135)) == (4, 5)


VIGILA = """
import assert from "node:assert/strict"; const { Vigilante } = await import(process.argv[1]);
const mon = (uid, especie, nivel = 2) => ({ uid, especie, mote: "HO", nivel, ps: 10, ps_max: 14, huevo: false }), a = mon("a", 152), riv = mon("b", 163);
const nueva = () => ({ e: [a], c: null, k: [], t: 0, m: 0, jugador() { return { nombre: "A", entrenador: 1, dinero: 0, medallas: this.m, tiempo: this.t }; }, mapa: () => 33, bolas: () => 5, ev: false, marca() { return this.ev; }, equipo() { return this.e; }, cajas() { return this.k; }, combate() { return this.c; } });
{ const p = nueva(), v = new Vigilante(p), da = (...x) => assert.deepEqual(x.map(() => v.mirar()[1].map(s => s.tipo)), x);
  da([]);
  p.c = { clase: 0, mio: [a], rival: [riv], activos: [a], enfrente: 163 }; da([], ["encuentro", "activo"], []);
  p.c = { ...p.c, mio: [{ ...a, ps: 0 }] }; da(["muerte"], []);
  p.c = null; p.k = [{ mons: [riv] }]; da(["captura"], []);
  p.t = 50; da([]); p.t = 49; da(["atras"], []); }
for (const [clase, ev, es] of [[0, false, false], [0, true, true], [0x100, false, true]]) {      // salvaje, fijo del mapa y legendario errante
  const p = nueva(), v = new Vigilante(p); p.ev = ev; p.c = { clase, mio: [a], rival: [riv], activos: [a], enfrente: 163 }; v.mirar();
  assert.equal(v.mirar()[1].find(s => s.tipo === "encuentro").evento, es); }
{ const p = nueva(); p.e = [{ ...a, nivel: 13 }, { ...a, uid: "c", huevo: true }];       // el nivel que cuenta es el de antes del combate
  let v = new Vigilante(p); const pasa = (n = 1) => Array.from({ length: n }, () => v.mirar()[1]).flat().filter(s => s.tipo === "medalla"), niveles = l => l.map(s => [s.medalla, s.equipo.map(m => m.nivel)]);
  pasa(30); const pelea = { clase: 1, mio: [a], rival: [riv], activos: [a], enfrente: 163 };
  p.c = pelea; pasa(30); p.e = [{ ...a, nivel: 15 }];                                   // el juego apunta la subida un instante antes de cerrar el combate
  for (const c of [pelea, null, pelea, null]) { p.c = c; assert.deepEqual(pasa(), []); }        // y la estructura del combate parpadea
  pasa(10); v = new Vigilante(p, JSON.parse(JSON.stringify(v.memoria())));              // se cierra y se sigue justo antes de recibir la medalla
  p.m = 1; const e = v.mirar(); assert.equal(e[0].medallas, 0); assert.deepEqual(e[1], []);
  assert.deepEqual(niveles(pasa()), [[0, [13]]]); assert.deepEqual(pasa(5), []);
  pasa(20); p.c = pelea; pasa(3); p.c = null; p.m = 3; assert.deepEqual(niveles(pasa(3)), [[1, [15]]]);       // otro combate: ahora sí cuentan los niveles nuevos
  p.m = 0xFF; assert.deepEqual(pasa(3), []); }                                          // varias de golpe: es otra partida cargada, no un combate
console.log("true");
"""


def test_vigilante():
    assert node(VIGILA, "lector.js")


REGALA = """
import assert from "node:assert/strict"; const r = await import(process.argv[1]);
const ram = new Uint8Array(1 << 16), v = new DataView(ram.buffer), p = { b: { 3: 0x100, 5: 0x40 }, v };
const mira = (i, n) => Array.from({ length: n }, (_, k) => [v.getUint16(0x100 + 4 * (i + k), true), v.getUint16(0x102 + 4 * (i + k), true)]);
const pon = (i, id, n) => { v.setUint16(0x100 + 4 * i, id, true); v.setUint16(0x102 + 4 * i, n, true); };
const MO = [15, 19, 57, 70, 250, 249, 127, 431], mts = Array.from({ length: 92 }, (_, i) => 200 + i), T = 0x2000, leo = () => mts.map((_, i) => v.getUint16(T + 2 * i, true));
assert(!r.ajustar(p, mts, 417)); p.mts = undefined;                                          // sin tabla no se toca nada
mts.forEach((m, i) => v.setUint16(T + 2 * i, m, true)); MO.forEach((m, i) => v.setUint16(T + 184 + 2 * i, m, true));
assert(r.ajustar(p, mts, 417)); assert.deepEqual(leo(), mts.map((m, i) => i === 89 ? 148 : m));            // solo cambia la prestada
r.ajustar(p, mts, null); assert.deepEqual(leo(), mts);                                       // y al gastarla vuelve a ser la de su ROM
assert.deepEqual(r.elegir(p, mts, []), { objeto: 417, prestada: true }); assert.deepEqual(r.elegir(p, mts, [417]), { objeto: 414, prestada: true });
assert.deepEqual(r.elegir(p, mts.map((m, i) => i === 63 ? 148 : m), []), { objeto: 391, prestada: false });  // su ROM ya tiene una
pon(0, 17, 3); pon(215, 330, 2); pon(216, 418, 1); pon(217, 420, 1);
assert(!r.cuantos(p, 216) && !r.cuantos(p, 417) && !r.pesca(p)); assert(r.meter(p, 216) && r.meter(p, 417)); assert.deepEqual([216, 417, 330].map(x => r.cuantos(p, x)), [1, 1, 2]);
assert.deepEqual(mira(0, 3), [[17, 3], [216, 1], [0, 0]]); assert.deepEqual(mira(215, 5), [[330, 2], [417, 1], [418, 1], [420, 1], [0, 0]]);
assert.deepEqual(r.elegir(p, mts, []), { objeto: 414, prestada: true });                      // si ya tiene la 90, otra
assert(r.meter(p, 417)); assert.equal(r.cuantos(p, 417), 2);
assert(r.meter(p, 50, 20) && r.meter(p, 50, 10)); assert.equal(r.cuantos(p, 50), 30); assert(r.meter(p, 50, 969) && !r.meter(p, 50, 1)); assert.equal(r.cuantos(p, 50), 999);
assert.deepEqual(mira(328, 2), [[50, 999], [0, 0]]); pon(328, 50, 1); pon(0, 17, 3); pon(1, 50, 10); pon(2, 79, 4); pon(3, 0, 0); assert(r.descolocados(p));       // los de la 1.15.0
assert.equal(r.recolocar(p), 10); assert.deepEqual(mira(0, 4), [[17, 3], [79, 4], [0, 0], [0, 0]]); assert.equal(r.cuantos(p, 50), 11); assert(!r.descolocados(p) && !r.recolocar(p));
pon(1, 216, 1); pon(2, 0, 0);
pon(165, 445, 1); assert(r.pesca(p)); for (let i = 0; i < 165; i++) pon(i, 20 + i, 1); assert(!r.meter(p, 216)); assert.deepEqual(mira(165, 1), [[445, 1]]);      // lleno: no pisa el bolsillo de al lado
{ const q = { m: true, marca(i, x) { assert.equal(i, 0x1C2); if (x !== undefined) this.m = !!x; return this.m; } };       // el árbol de la Ruta 36
  assert.equal(r.devolver(q, 40), null); assert(q.m); assert.equal(r.devolver(q, 41), false); assert(!q.m); assert.equal(r.devolver(q, 41), true); }
assert(r.anda([1, 5, 5], [1, 6, 5]) && !r.anda([1, 5, 5], [1, 5, 5]) && !r.anda([1, 5, 5], [2, 6, 5]) && !r.anda([1, 5, 5], [1, 9, 5]) && !r.anda(null, [1, 5, 5]));
const rom = new Uint8Array(0x8000), w = new DataView(rom.buffer); w.setUint32(0x20, 0x4000, true); w.setUint32(0x28, 0x2000000, true); w.setUint32(0x2C, 0x1000, true);
assert.equal(r.ensenan(rom), null); w.setUint32(0x4100, 0xDEC00621, true); assert.equal(r.ensenan(rom), null);
mts.forEach((m, i) => w.setUint16(0x4200 + 2 * i, m, true)); MO.forEach((m, i) => w.setUint16(0x4200 + 184 + 2 * i, m, true)); assert.deepEqual(r.ensenan(rom), mts);
console.log("true");
"""


def test_regalos_en_la_mochila():
    assert node(REGALA, "regalos.js")


def test_con_que_partida_se_empieza():
    l = lambda hay=True, base=0, sucio=False: dict(hay=hay, base=base, sucio=sucio)
    r = lambda version=0, **p: dict(version=version, partidas={k: dict(version=x) for k, x in p.items()})
    casos = [((l(), r()), dict(que="local")), ((l(base=4, sucio=True), r(4, sav=1, web=4)), dict(que="local")),
             ((l(False), r(4, sav=3, web=4)), dict(que="bajar", punto=True)), ((l(False, 4), r(4, sav=4)), dict(que="bajar", punto=False)),
             ((l(base=2), r(5, sav=5, web=4)), dict(que="bajar", punto=False)), ((l(base=2, sucio=True), r(5, sav=5)), dict(que="conflicto", punto=False)),
             ((l(base=2, sucio=True), r(5, web=5)), dict(que="conflicto", punto=True))]
    guion = "import { readFileSync } from 'fs'; const { decidir } = await import(process.argv[1]); console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(c => decidir(...c))));"
    assert node(guion, "nube.js", entrada=[c for c, _ in casos]) == [x for _, x in casos]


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
    dos = bytearray(partida(9, 100, 4))
    dos[0x40000:0x40000 + 0xF628] = partida(9, 200, 5)[:0xF628]
    rota = bytearray(dos)
    rota[0x40000 + 0x500] ^= 1                              # a medio escribir: vale la copia anterior
    savs = [partida(3000000000, 3725, 2, 0x40000), partida(5, 77), bytes(dos), bytes(rota), b"\xff" * 524288]
    guion = """import { readFileSync } from 'fs'; const { leerPartida } = await import(process.argv[1]);
      console.log(JSON.stringify([null, ...JSON.parse(readFileSync(0, 'utf8'))].map(s => { const r = leerPartida(s && new Uint8Array(Buffer.from(s, 'base64'))); return [r.id, r.tiempo]; })));"""
    assert node(guion, "nube.js", entrada=[base64.b64encode(s).decode() for s in savs]) == [[None, None], [3000000000, 3725], [5, 77], [9, 200], [9, 100], [None, None]]


def test_gana_la_mas_nueva_pero_no_una_empezada_por_error():
    p = lambda id=1, tiempo=401, t=100, nunca=False: dict(id=id, tiempo=tiempo, t=t, nunca=nunca)
    casos = [((p(t=200), p(t=100)), True), ((p(t=100), p(t=200)), False),
             ((p(nunca=True, t=1), p(None, 900, 200)), True),               # la de siempre, contra una nueva sin guardar
             ((p(nunca=True, t=1), p(2, 900, 200)), True),                  # ... o recién guardada
             ((p(nunca=True, t=1), p(2, 36000, 200)), False),               # pero no contra una de diez horas
             ((p(None, 900, 200), p(1, 401, 100)), False), ((p(None, 9000, 1), p(1, 401, 100)), True),
             ((p(2, t=200), p(1, 90000, 100)), True)]                       # ha vuelto a empezar a propósito
    guion = "import { readFileSync } from 'fs'; const { ganaLocal } = await import(process.argv[1]); console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(c => ganaLocal(...c))));"
    assert node(guion, "nube.js", entrada=[c for c, _ in casos]) == [x for _, x in casos]


def test_autoguardado_del_servidor():
    guion = """const { desempaquetar, empaquetar } = await import(process.argv[1]); const datos = new Uint8Array(5000).fill(120), r = desempaquetar(empaquetar({ sha: "a", tiempo: 3, datos }));
      console.log(JSON.stringify([r.sha, r.tiempo, Buffer.compare(r.datos, datos)]));"""
    assert node(guion, "nube.js") == ["a", 3, 0]


def test_parche_malicioso():
    base = b"abcdefgh" * 100

    def hacer(ops, lit=b""):
        return b"SLKP1\n" + zlib.compress(struct.pack("<I", len(ops)) + b"".join(struct.pack("<3I", *o) for o in ops) + lit, wbits=31)
    bueno, fin = hacer([(8, 16, 3)], b"XYZ"), base[8:24] + b"XYZ"
    casos = [(bueno, len(fin)), (hacer([(790, 100, 0)]), 100), (hacer([(0, 0, 50)], b"x"), 50), (hacer([(0, 800, 0)] * 50), 800), (bueno[:-9], 19), (b"", 1),
             (b"SLKP1\n" + zlib.compress(struct.pack("<I", 2**31), wbits=31), 10), (bueno, 0), (bueno, 20)]
    guion = """import { readFileSync } from 'fs'; const { aplicar } = await import(process.argv[1]), b = x => new Uint8Array(Buffer.from(x, 'base64')), [base, casos] = JSON.parse(readFileSync(0, 'utf8')), r = [];
      for (const [p, t] of casos) r.push(await aplicar(b(base), b(p), t).then(x => Buffer.from(x).toString('latin1'), e => e.message));
      console.log(JSON.stringify(r));"""
    b64 = lambda x: base64.b64encode(x).decode()
    assert node(guion, "preparar.js", entrada=[b64(base), [(b64(p), t) for p, t in casos]]) == [fin.decode()] + ["El parche del locke está dañado."] * 8


def test_el_emulador_no_lleva_rutas_de_quien_lo_compila():
    for f in ("ds.wasm", "ds.js"):
        with open(os.path.join(WEB, "emu", f), "rb") as g:
            d = g.read().lower().replace(b"/home/web_user", b"")      # la carpeta ficticia de Emscripten
        assert not any(x in d for x in (b":/users/", b":\\users\\", b"/home/", b"scratchpad")), f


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
    assert node(RECORTADA, "emu/ds.js") == [7] * 4 + [0xFF] * 32


MENCIONES = """
import assert from "node:assert/strict"; const { trozos, esPara, sugerencias } = await import(process.argv[1]);
const N = ["Ana", "Ana-2", "bro_1"], para = (t, n) => esPara(trozos(t, N), n);
assert.deepEqual(trozos("hola @ana, mira", N), [["hola ", null], ["@ana", "ana"], [", mira", null]]); assert.deepEqual(trozos("@nadie @a", N), [["@nadie @a", null]]);
assert(para("@ANA-2!", "Ana-2") && !para("@Ana-2", "Ana") && para("(@bro_1)", "bro_1") && para("@ana- ven", "Ana") && para("@everyone", "Ana") && para("@All ya", "x"));
assert(!para("a@ana.es", "Ana") && !para("@@ana", "Ana") && !para("@anabel", "Ana") && !para("ana", "Ana"));
assert.deepEqual(sugerencias("dile a @a", N), { desde: 8, escrito: "a", valen: ["Ana", "Ana-2", "all"] }); assert.equal(sugerencias("@ana ", N), null); assert.equal(sugerencias("x@a", N), null); assert.equal(sugerencias("@", N).valen.length, 5);
console.log("true");
"""


def test_menciones():
    assert node(MENCIONES, "../menciones.js")


def test_guardar_una_copia():
    """Siempre llega el archivo: compartido en el móvil, y descargado en el ordenador o si el navegador no deja compartirlo."""
    r = node("""
const { entregar } = await import(process.argv[1]), sal = [];
for (const [movil, puede, error] of [[false, true, null], [true, true, null], [true, false, null], [true, true, "NotAllowedError"], [true, true, "AbortError"]]) {
  const hecho = [];
  const nav = { canShare: () => puede, share: async () => { hecho.push("comparte"); if (error) throw new DOMException("", error); } };
  sal.push([await entregar({}, { movil, nav, bajar: () => hecho.push("baja") }), ...hecho]);
}
sal.push(await entregar({}, { movil: true, nav: {}, bajar: () => {} }));
console.log(JSON.stringify(sal));
""", "copia.js")
    bajada = "Copia hecha. La tienes en Descargas."
    assert r == [[bajada, "baja"], ["Copia hecha.", "comparte"], [bajada, "baja"], [bajada, "comparte", "baja"], ["", "comparte"], bajada]


def test_el_gatillo_de_acelerar_no_tiembla():
    """Cada pulsación cuenta una vez, aunque el gatillo sea analógico, tenga holgura o el mando salga repetido."""
    r = node("""
globalThis.addEventListener ??= () => {};
const { Gatillo } = await import(process.argv[1]);
const cuenta = f => { const g = new Gatillo(); let n = 0; for (let t = 0; t < 1500; t += 5) n += g.pulsa(f(t), t); return n; };
const entre = (t, a, b) => t > a && t < b ? 1 : 0, tiembla = t => Math.floor(t / 17) % 2 ? .06 : -.06;
console.log(JSON.stringify([
  cuenta(t => entre(t, 200, 400)),
  cuenta(t => entre(t, 200, 300) || entre(t, 450, 550)),
  cuenta(t => t < 200 || t > 900 ? 0 : 1 - Math.abs(t - 550) / 350 + tiembla(t)),
  cuenta(t => .12 + tiembla(t)),
  cuenta(t => entre(t, 200, 300) || entre(t, 320, 420)),
]));
""", "controles.js")
    assert r == [1, 2, 1, 0, 1]


def test_enlaza_tandas_solo_si_no_llega():
    """Acelerando en un dispositivo justo no espera a la pantalla entre tandas; en uno que va sobrado, sí."""
    r = node("""
const { Juego } = await import(process.argv[1]);
let t = 0; performance.now = () => t;
const sal = [];
for (const [ms, veces] of [[3, 3], [12, 3], [12, 1], [25, 1]]) {
  const j = Object.assign(Object.create(Juego.prototype), { marcha: true, veces, cuesta: 0, debe: 0, n: 0, velocidad: 100, medida: [t, 0], antes: t });
  let enlaces = 0;
  j.cuadro = () => { t += ms; j.n++; }; j.encadena = () => enlaces++;
  for (let i = 0; i < 20; i++) { t += 17; j.avanza(); }
  sal.push(enlaces > 10 ? "enlaza" : enlaces ? "a veces" : "espera");
}
console.log(JSON.stringify(sal));
""", "juego.js")
    assert r == ["espera", "enlaza", "espera", "enlaza"]


def test_resumen_de_la_medicion():
    assert node("""
const { resume } = await import(process.argv[1]);
console.log(JSON.stringify(resume([300.4, 500, 800, 900, 100, 910])));
""", "medir.js") == {"arranque": 300, "sostenido": 900}


def test_columnas_de_rutas():
    r = node("""
const { columnas } = await import(process.argv[1]), J = [1, 2, 3, 4].map(id => ({ id }));
const ve = (orden, ocultos, jug = J) => { const c = columnas(jug, { orden, ocultos }); return [c.todos.map(j => j.id).join(""), c.vistos.map(j => j.id).join("")]; };
console.log(JSON.stringify([ve([], []), ve([3, 1], []), ve([4, 3, 2, 1], [3]), ve([9, 2], [9, 1]), ve([], [1, 2, 3, 4]), ve([2], [2], [])]));
""", "../columnas.js")
    # los que entran después van al final y se ven, y nunca se queda la tabla sin nadie
    assert r == [["1234", "1234"], ["3124", "3124"], ["4321", "421"], ["2134", "234"], ["1234", "1234"], ["", ""]]


def test_los_tableros_del_casino_se_resuelven_sin_arriesgar():
    r = node("""
const { Casino, busca, reparte, tandas } = await import(process.argv[1]);
const casillas = s => [...s].map(Number), cuenta = t => [1, 2, 3, 4].map(x => t.filter(y => y === x).length).join();
// una partida de mentira: 4 MB con el tablero en `A`
const A = 250003, ram = new Uint8Array(4 << 20), p = { r: ram, v: new DataView(ram.buffer), p: new Int32Array(ram.buffer), mapa: () => p.m, m: 536 };
const pon = t => { const b = A * 4, v = x => x === 4 ? 0 : x; ram.fill(0, b, b + 380); t.forEach((x, k) => { p.p[A + 3 * k] = x; }); for (let i = 0; i < 5; i++) for (let k = 0; k < 5; k++) { ram[b + 300 + i] += v(t[k * 5 + i]); ram[b + 305 + i] += v(t[i * 5 + k]); ram[b + 310 + i] += t[k * 5 + i] === 4; ram[b + 315 + i] += t[i * 5 + k] === 4; } p.v.setUint16(b + 326, t.reduce((m, x) => m * (v(x) || 1), 1), true); };
const hay = () => { const l = busca(p); return l.length === 1 && l[0].a === A ? l[0].t : null; };
const malo = casillas("2414141432143411411224141"), malo8 = casillas("2414132413414324413144132"), facil = casillas("1121344114411111121144112"), c = new Casino(), sal = {};
sal.azar = [tandas(malo), tandas(malo8), tandas(facil)];
pon(malo); c.mirar(p); sal.yaEstaba = hay().join("") === malo.join("");                       // al abrir la partida, las pistas pueden estar a la vista
pon(malo8); sal.cambia = c.mirar(p); const t = hay(); sal.igualesCartas = cuenta(t) === cuenta(malo8); sal.seguro = tandas(t) > 0;
p.p[A + 1] = 4; c.mirar(p); p.p[A + 1] = 0; c.mirar(p); sal.marcas = hay().join("") === t.join("");       // poner y quitar marcas no lo cambia
pon(facil); sal.yaValia = c.mirar(p);
p.m = 40; pon(malo); sal.fuera = c.mirar(p); p.m = 536; c.mirar(p); sal.alVolver = hay().join("") === malo.join("");
sal.todos = [[6, 3, 1], [7, 0, 4], [8, 6, 1], [10, 2, 4], [10, 9, 0], [10, 0, 6], [13, 1, 6], [13, 9, 1], [10, 0, 7], [10, 7, 3]].map(([v, d, x]) => { const b = reparte([...Array(v).fill(4), ...Array(d).fill(2), ...Array(x).fill(3), ...Array(25 - v - d - x).fill(1)]); return !!b && tandas(b) > 0; });
console.log(JSON.stringify(sal));
""", "casino.js")
    assert r.pop("azar") == [0, 0, 1]
    assert r.pop("todos") == [True] * 10
    assert r == dict(yaEstaba=True, cambia=True, igualesCartas=True, seguro=True, marcas=True, yaValia=False, fuera=False, alVolver=True)

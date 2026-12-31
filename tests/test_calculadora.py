"""La calculadora de daño, con Node: que da lo mismo que el simulador de Pokémon Showdown y que sus estadísticas son las del servidor."""
import json, os, random

from servidor import fuerza
from test_navegador import node, pytestmark  # noqa: F401  (se salta si no hay Node)

AQUI = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(AQUI), "servidor", "web")
LEE = """
import { readFileSync } from "node:fs";
const C = await import(process.argv[1]), T = JSON.parse(readFileSync(process.argv[2] + "/tablas.json")), G = JSON.parse(readFileSync(process.argv[2] + "/generaciones.json")), casos = JSON.parse(readFileSync(0));
"""


def test_da_lo_mismo_que_showdown():
    """`danos.json`: [generación, quién ataca, quién recibe, ataque, combate, [mínimo, máximo] del simulador]."""
    guion = LEE + """
const l = p => ({ ...p, tipos: C.tiposDe(T, p.especie, 0, p.g), peso: G.pesos[p.especie] });
console.log(JSON.stringify(casos.map(([g, a, d, m, op]) => { const r = C.golpe(l({ ...a, g }), l({ ...d, g }), m, g, op); return r.eficacia === 0 ? [0, 0] : [r.min, r.max]; })));"""
    with open(os.path.join(AQUI, "danos.json"), encoding="utf8") as f:
        casos = json.load(f)
    # Presente (217) puede curar en vez de pegar: su mínimo es 0 y el simulador se probó pegando
    assert [r if c[3][0] != 217 else c[5] for c, r in zip(casos, node(guion, "../calcula.js", WEB, entrada=casos))] == [c[5] for c in casos]


def test_las_estadisticas_son_las_del_servidor():
    az = random.Random(5)
    m = [dict(especie=e, forma=f, nivel=az.randint(1, 100), naturaleza=az.randint(0, 24), ivs=[az.randint(0, 31) for _ in range(6)], evs=[az.randint(0, 255) for _ in range(6)])
         for e, f in [*((e, 0) for e in range(1, 494)), (386, 1), (386, 2), (386, 3), (413, 1), (413, 2), (479, 5), (487, 1), (492, 1)]]
    casos = [[x, g] for x in m for g in (4, 6, 9)]
    assert node(LEE + "console.log(JSON.stringify(casos.map(([m, g]) => C.estadisticas(G, m, g))));", "../calcula.js", WEB, entrada=casos) == [fuerza.estadisticas(x, g) for x, g in casos]


def test_en_cuantos_ataques_cae():
    guion = LEE + """
const p = (est, x) => ({ especie: 16, nivel: 17, habilidad: 0, objeto: 0, amistad: 70, genero: 0, ivs: Array(6).fill(15), est, tipos: [0, 2], ps: est[0], estado: "", sube: [0, 0, 0, 0, 0, 0], peso: 18, ...x });
const a = p([50, 30, 25, 30, 30, 25]), g = (m, x) => C.golpe(a, p([50, 30, 25, 30, 30, 25], x), m, 4);
console.log(JSON.stringify([g([33, 0, 0, 40]).tumba, g([33, 0, 0, 40], { ps: 1 }).tumba, g([33, 0, 0, 1], { ps: 50 }).tumba, g([89, 4, 0, 100]).porque, g([42, 6, 0, 25], { tipos: [14, 14] }).golpes, g([68, 1, 0, 1]).nota]));"""
    r = node(guion, "../calcula.js", WEB, entrada=[])
    desde, seguro, p = r[0]
    assert 1 < desde <= seguro and 0 < p <= 1 + 1e-9
    assert r[1] == [1, 1, r[1][2]] and r[2:] == [None, "No le afecta", "De 2 a 5 golpes", "Depende del golpe que reciba"]


def test_debilidades():
    """Lo que dice de cada tipo tiene que cuadrar con lo que quita un ataque de ese tipo."""
    guion = LEE + """
const p = (tipos, habilidad = 0, objeto = 0) => C.debilidades({ tipos, habilidad, objeto }, casos).filter(([, x]) => x !== 1);
console.log(JSON.stringify([p([13, 13]), p([6, 2])[0], p([14, 14], 116).slice(0, 3), p([13, 13], 26), p([13, 13], 26, 278), p([0, 0], 25).filter(([, x]) => x)]));"""
    r = node(guion, "../calcula.js", WEB, entrada=4)
    assert r == [[[4, 2], [2, .5], [8, .5], [13, .5]], [5, 4], [[6, 1.5], [7, 1.5], [17, 1.5]], [[2, .5], [8, .5], [13, .5], [4, 0]], [[4, 2], [2, .5], [8, .5], [13, .5]], [[1, 2]]]
    compara = LEE + """
const est = [300, 200, 200, 200, 200, 200], b = { especie: 16, nivel: 50, objeto: 0, amistad: 70, genero: 2, ivs: Array(6).fill(15), est, ps: 300, estado: "", sube: [0, 0, 0, 0, 0, 0], peso: 100 }, mal = [];
for (const g of [4, 9]) for (const h of [0, 10, 11, 18, 25, 26, 31, 47, 78, 85, 87, 111, 114, 116]) for (let i = 0; i < 18; i++) for (let j = i; j < 18; j++) if (i !== 9 && j !== 9) {
  const d = { ...b, tipos: [i, j], habilidad: h };
  for (const [t, x] of C.debilidades(d, g)) { const r = C.golpe({ ...b, tipos: [9, 9], habilidad: 0 }, d, [33, t, 0, 100], g), z = r.eficacia ? r.max / 46 : 0; if (Math.abs(z - x) > .06 * Math.max(1, x)) mal.push([g, h, i, j, t, x, z]); }
}
console.log(JSON.stringify(mal.slice(0, 5)));"""
    assert node(compara, "../calcula.js", WEB, entrada=0) == []

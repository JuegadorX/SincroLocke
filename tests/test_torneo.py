"""SOT y torneos."""
import json, random, shutil, time

import pytest

from servidor import torneo as cuadro
from servidor.fuerza import estadisticas, sot
from test_navegador import node
from test_servidor import CLAVE, envio, m, mon  # noqa: F401


def test_estadisticas_de_verdad():
    # Garchomp de nivel 78, el ejemplo clásico: Firme, IV y EV variados
    g = mon(especie=445, nivel=78, naturaleza=3, ivs=[24, 12, 30, 5, 16, 23], evs=[74, 190, 91, 23, 48, 84])
    assert estadisticas(g, 4) == [289, 278, 193, 171, 135, 171]
    assert estadisticas(mon(especie=292, nivel=50), 4)[0] == 1
    assert estadisticas(mon(especie=386, forma=1, nivel=100, naturaleza=0, ivs=[31] * 6), 4)[1] == 2 * 180 + 31 + 5
    # Dos leídos de una partida: los PS que dice el propio juego
    assert estadisticas(mon(especie=16, nivel=2, ivs=[6, 27, 15, 0, 27, 10]), 9)[0] == 13
    assert estadisticas(mon(especie=443, nivel=5, ivs=[21, 13, 14, 7, 29, 16]), 9)[0] == 21
    # Las estadísticas base dependen de la generación de la ROM: Pikachu tiene más defensa desde la sexta
    assert sum(estadisticas(mon(especie=25, nivel=50), 9)) > sum(estadisticas(mon(especie=25, nivel=50), 4))


def test_sot():
    uno = mon(nivel=5)
    assert 900 < sot([uno], None) < 1100 and sot([], 4) is None
    assert sot([uno, uno], 4) - sot([uno], 4) in (240, 241, 242)
    assert sot([mon(nivel=20)] * 6, 4) > sot([mon(nivel=20)] * 5, 4) > sot([mon(nivel=10)] * 6, 4)


def test_orden_del_cuadro():
    assert cuadro.orden(2) == [1, 2] and cuadro.orden(4) == [1, 4, 2, 3] and cuadro.orden(8) == [1, 8, 4, 5, 2, 7, 3, 6]
    for n in (16, 32, 64):
        o = cuadro.orden(n)
        assert sorted(o) == list(range(1, n + 1)) and all(a + b == n + 1 for a, b in zip(o[::2], o[1::2]))


@pytest.fixture
def t(m):
    """`t(n)` llena el locke con n jugadores, del más fuerte al más flojo, y devuelve sus clientes."""
    def llena(n):
        with m.db.tx() as c:
            clave = c.execute("SELECT clave FROM usuarios WHERE nombre='jefe'").fetchone()[0]
            for i in range(n):
                u = c.execute("INSERT INTO usuarios(nombre,clave,creado) VALUES(?,?,0)", (f"j{n - i:02}", clave)).lastrowid      # nombres al revés que la fuerza
                c.execute("INSERT INTO miembros VALUES(?,?)", (m.id, u))
                c.execute("INSERT INTO jugadores(locke,usuario,estado,tiempo,visto) VALUES(?,?,?,1,1)", (m.id, u, json.dumps(envio(equipo=[mon(nivel=90 - i)])["estado"])))
                c.execute("INSERT INTO sesiones VALUES(?,?,'web',?)", (__import__("servidor.seguridad", fromlist=["huella"]).huella(f"t{u}"), u, 2**40))
                ids.append(u)
        return ids
    ids = []
    m.llena = llena
    m.como = lambda u: m.nuevo(cookies={"__Host-sincrolocke": f"t{u}"})
    m.torneo = lambda d, u=None, n="": (m.como(u) if u else m.jefe).post(f"/api/lockes/{m.id}/torneo{n and '/' + str(n)}", json=d)
    m.mira = lambda u=None: (m.como(u) if u else m.jefe).get(f"/api/lockes/{m.id}").json()

    def hecho(jugadores):
        """Abre la inscripción, apunta a esos y la cierra."""
        assert m.torneo(dict(cierra=int(time.time()) + 3600)).status_code == 200
        x = m.mira()["torneos"][0]["id"]
        for u in jugadores:
            assert m.torneo(dict(apuntarse=True), u, x).status_code == 200
        return m.torneo(dict(cerrar=True), None, x).status_code
    m.hecho = hecho
    return m


@pytest.mark.parametrize("n", [2, 3, 4, 5, 6, 7, 8, 9, 13, 16, 17, 33, 64])
def test_torneo_entero(t, n):
    ids = t.llena(n)
    d = t.mira()
    assert [j["id"] for j in d["jugadores"]][:n] == ids and [j["sot"] for j in d["jugadores"]][:n] == sorted((j["sot"] for j in d["jugadores"][:n]), reverse=True)
    revueltos = random.sample(ids, n)
    assert t.hecho(revueltos) == 200
    x = t.mira()["torneos"][0]
    assert [j["id"] for j in x["jugadores"]] == ids
    total = max(c["hueco"] for c in x["combates"] if c["ronda"] == 1) * 2 + 2
    directos = [c for c in x["combates"] if c["ronda"] == 1 and c["b"] is None]
    assert {c["a"] for c in directos} == set(ids[:total - n]) and all(c["ganador"] == c["a"] for c in directos)
    # Gana siempre el mejor: así se ve que 1 y 2 solo se cruzan en la final
    jugados = 0
    with t.db.tx() as c:
        fila = lambda: c.execute("SELECT * FROM torneos WHERE id=?", (x["id"],)).fetchone()
        while fila()["estado"] == "abierto":
            k = c.execute("SELECT * FROM combates WHERE torneo=? AND a IS NOT NULL AND b IS NOT NULL AND ganador IS NULL ORDER BY random() LIMIT 1", (x["id"],)).fetchone()
            gana, avisos = min(k["a"], k["b"]), []
            assert cuadro.resultado(c, fila(), k["a"], k["ronda"], k["hueco"], gana, False, avisos) is None
            assert c.execute("SELECT ganador FROM combates WHERE torneo=? AND ronda=? AND hueco=?", (x["id"], k["ronda"], k["hueco"])).fetchone()[0] is None
            assert cuadro.resultado(c, fila(), k["b"], k["ronda"], k["hueco"], gana, False, avisos) is None
            jugados += 1
            assert jugados < 100
    x = t.mira()["torneos"][0]
    final = x["combates"][-1]
    assert jugados == n - 1 and x["ganador"] == ids[0] and {final["a"], final["b"]} == set(ids[:2]) and "equipo" not in x["jugadores"][0]
    assert t.mira()["historial"][0]["tipo"] == "torneo_gana"


def test_resultados(t):
    a, b, c, d = t.llena(4)
    assert t.hecho([c, a, d, b]) == 200
    n = t.mira()["torneos"][0]["id"]
    ver = lambda r, h: next(k for k in t.mira()["torneos"][0]["combates"] if (k["ronda"], k["hueco"]) == (r, h))
    di = lambda u, g, r=1, h=0, **k: t.torneo(dict(ronda=r, hueco=h, ganador=g, **k), u, n).status_code
    assert (ver(1, 0)["a"], ver(1, 0)["b"], ver(1, 1)["a"], ver(1, 1)["b"]) == (a, d, b, c)
    assert di(b, a) == 409 and di(a, b) == 409 and di(a, a, r=2) == 409 and di(a, a, decidir=True) == 403
    assert di(a, a) == 200 and ver(1, 0)["ganador"] is None                              # solo lo dice uno
    assert di(d, d) == 200 and ver(1, 0)["ganador"] is None                              # no coinciden
    assert di(d, a) == 200 and ver(1, 0)["ganador"] == a and ver(2, 0)["a"] == a         # lo corrige: avanza
    assert di(d, d) == 409 and ver(1, 0)["ganador"] == a                                 # ya no se cambia
    assert di(None, c, h=1, decidir=True) == 200 and ver(1, 1)["decidido"] == 1 and ver(2, 0)["b"] == c
    # El equipo del torneo es el del principio, aunque luego cambie
    with t.db.tx() as x:
        x.execute("UPDATE jugadores SET estado=? WHERE usuario=?", (json.dumps(envio(equipo=[mon(nivel=3)])["estado"]), a))
    j = t.mira()["torneos"][0]["jugadores"][0]
    assert j["id"] == a and j["equipo"][0]["nivel"] == 90 and t.mira()["jugadores"][0]["id"] == b
    assert di(a, a, r=2) == 200 and di(c, a, r=2) == 200
    x = t.mira()["torneos"][0]
    assert x["estado"] == "acabado" and x["ganador"] == a and di(a, c, r=2) == 409
    assert t.mira()["historial"][0]["datos"] == dict(jugadores=4, contra=c)


def test_cancelar_y_datos_raros(t):
    a, b = t.llena(2)
    t.hecho([a, b])
    n = t.mira()["torneos"][0]["id"]
    for malo in ({}, dict(cancelar=False), dict(ronda=1), dict(ronda=1, hueco=0), dict(ronda=1, hueco=0, ganador=a, cancelar=True), dict(cancelar=True, decidir=True), dict(ronda=0, hueco=0, ganador=a), dict(ronda=1, hueco=0, ganador="1"), dict(cerrar=False), dict(apuntarse=1), dict(apuntarse=True, cierra=5), dict(cierra=-1), dict(cerrar=True, cancelar=True)):
        assert t.torneo(malo, None, n).status_code == 400, malo
    assert t.torneo(dict(cancelar=True), a, n).status_code == 403
    assert t.torneo(dict(cancelar=True), None, n + 1).status_code == 404
    assert t.nuevo().post(f"/api/lockes/{t.id}/torneo/{n}", json=dict(cancelar=True)).status_code == 401
    assert t.torneo(dict(cancelar=True), None, n).status_code == 200 and t.mira()["torneos"] == []
    assert t.torneo(dict(ronda=1, hueco=0, ganador=a), a, n).status_code == 404
    assert t.hecho([a, b]) == 200                                                        # se puede empezar otro
    # Con el token de la app se puede votar, pero nadie es administrador
    app = t.nuevo()
    app.headers["Authorization"] = "Bearer " + app.post("/api/cliente/entrar", json=dict(usuario="jefe", clave=CLAVE)).json()["token"]
    assert app.post(f"/api/lockes/{t.id}/torneo/{n + 1}", json=dict(cancelar=True)).status_code == 403
    t.db.borrar_lockes([t.id])
    assert t.db.todo("SELECT * FROM torneos") == t.db.todo("SELECT * FROM inscritos") == t.db.todo("SELECT * FROM combates") == []


def test_los_muertos_y_los_huevos_no_suman(t):
    a, b = t.llena(2)
    with t.db.tx() as c:
        c.execute("UPDATE jugadores SET estado=? WHERE usuario=?", (json.dumps(envio(equipo=[mon("0000000a", nivel=50), mon("0000000b", nivel=99), mon("0000000c", nivel=1, huevo=True)])["estado"]), a))
        c.execute("INSERT INTO muertes(locke,usuario,uid,especie,mote,nivel,lugar,momento) VALUES(?,?,'0000000b',152,'X',99,126,1)", (t.id, a))
    d = t.mira()["jugadores"]
    assert [j["id"] for j in d[:2]] == [b, a] and [f["uid"] for f in d[1]["fuerza"]] == ["0000000a"] and d[1]["sot"] == sot([mon(nivel=50)], None)
    assert len({j["color"] for j in d}) == len(d)


def test_inscripcion(t):
    a, b, c = t.llena(3)
    en = lambda s: dict(cierra=int(time.time()) + s)
    assert t.torneo(en(3600), a).status_code == 403
    assert [t.torneo(en(s)).status_code for s in (-5, 20, 91 * 86400)] == [409] * 3 and t.torneo({}).status_code == 400
    assert t.torneo(en(3600)).status_code == 200 and t.torneo(en(3600)).status_code == 409                # uno cada vez
    x = t.mira()["torneos"][0]
    n, di = x["id"], lambda d, u=None: t.torneo(d, u, n).status_code
    assert x["inscripcion"] is True and x["jugadores"] == x["combates"] == []
    assert di(dict(apuntarse=True), a) == 200 and di(dict(cerrar=True)) == 409                              # con uno no hay torneo
    assert t.ana.post(f"/api/lockes/{t.id}/torneo/{n}", json=dict(apuntarse=True)).status_code == 409 and di(dict(apuntarse=True)) in (403, 409)             # sin equipo no se entra
    assert di(dict(cerrar=True), a) == di(en(7200), a) == di(dict(cancelar=True), a) == 403
    assert di(dict(ronda=1, hueco=0, ganador=a), a) == 409
    # Cada uno ve solo su equipo, también el administrador, y los guardados no cambian al seguir jugando
    assert di(dict(apuntarse=True), b) == 200
    ve = lambda u=None: {j["id"]: j.get("equipo", [{}])[0].get("nivel") for j in t.mira(u)["torneos"][0]["jugadores"]}
    assert ve() == {a: None, b: None} and ve(a) == {a: 90, b: None} and ve(c) == {a: None, b: None}
    assert all("sot" not in j for j in t.mira()["torneos"][0]["jugadores"])
    nivel = lambda u, k: t.db.con.execute("UPDATE jugadores SET estado=? WHERE usuario=?", (json.dumps(envio(equipo=[mon(nivel=k)])["estado"]), u))
    nivel(a, 3); nivel(b, 95)
    assert ve(a)[a] == 90
    # Hasta que se cierre se puede cambiar por el de ahora, y borrarse
    cuantos = lambda: len(t.mira()["historial"])
    assert di(dict(apuntarse=True), b) == 200 and ve(b)[b] == 95 and t.mira()["historial"][0]["datos"] == dict(cuantos=1, otra=True)
    antes = cuantos()
    assert di(dict(apuntarse=True), b) == 200 and cuantos() == antes                                        # el mismo equipo: nada que apuntar
    assert di(dict(apuntarse=True), c) == 200 and di(dict(apuntarse=False), c) == 200 and list(ve()) == [a, b]
    assert di(en(7200)) == 200 and t.mira()["torneos"][0]["cierra"] > x["cierra"] + 3000
    # Se cierra solo al llegar la hora, con los que siguen en el locke
    assert di(dict(apuntarse=True), c) == 200 and t.mete(c, False) == 200
    with t.db.tx() as k:
        k.execute("UPDATE torneos SET cierra=? WHERE id=?", (int(time.time()) - 1, n))
    assert di(dict(apuntarse=True), a) == 409
    x = t.mira()["torneos"][0]
    assert x["inscripcion"] is False and [(j["id"], j["puesto"], j["equipo"][0]["nivel"]) for j in x["jugadores"]] == [(b, 1, 95), (a, 2, 90)]
    assert [(k["a"], k["b"]) for k in x["combates"]] == [(b, a)]
    assert di(dict(apuntarse=False), a) == di(dict(cerrar=True)) == di(en(7200)) == 409
    assert t.mira()["historial"][0]["tipo"] == "torneo"


def test_se_acaba_el_plazo_sin_gente(t):
    a, b = t.llena(2)
    t.torneo(dict(cierra=int(time.time()) + 3600))
    t.torneo(dict(apuntarse=True), a, t.mira()["torneos"][0]["id"])
    with t.db.tx() as k:
        k.execute("UPDATE torneos SET cierra=1")
    d = t.mira()
    assert d["torneos"] == [] and (d["historial"][0]["tipo"], d["historial"][0]["datos"]) == ("torneo_cancelado", dict(pocos=True))
    assert t.torneo(dict(cierra=int(time.time()) + 3600)).status_code == 200


def test_un_torneo_de_antes_de_la_inscripcion(tmp_path):
    from servidor.db import Base
    b = Base(str(tmp_path))
    with b.tx() as c:
        c.execute("INSERT INTO usuarios VALUES(1,'a','x',0,0)")
        c.execute("INSERT INTO lockes(id,nombre,creado) VALUES(1,'x',0)")
        c.execute("ALTER TABLE torneos DROP COLUMN cierra")
        c.execute("INSERT INTO torneos(locke,por,creado,momento,estado) VALUES(1,1,0,0,'abierto')")
        c.execute("INSERT INTO inscritos VALUES(1,1,1,1000,'[]')")
        c.execute("INSERT INTO combates(torneo,ronda,hueco,a) VALUES(1,1,0,1)")
    b.con.close()
    b = Base(str(tmp_path))
    x = cuadro.lista(b, 1, 9)[0]
    assert x["inscripcion"] is False and x["cierra"] is None and x["jugadores"][0]["sot"] == 1000


@pytest.mark.skipif(not shutil.which("node"), reason="necesita Node")
def test_lo_que_ofrece_la_calculadora(t):
    """De quién se puede elegir el equipo guardado, y contra quién le toca a cada uno."""
    a, b, c = t.llena(3)
    guion = "const { guardados, rival } = await import(process.argv[1]); import { readFileSync } from 'node:fs'; console.log(JSON.stringify(JSON.parse(readFileSync(0)).map(d => [guardados(d).map(j => [j.id, j.equipo[0].nivel]), rival(d)?.id ?? null])));"
    ve = lambda: node(guion, "../torneo.js", entrada=[t.mira(u) for u in (a, b, c)])
    assert ve() == [[[], None]] * 3
    t.torneo(dict(cierra=int(time.time()) + 3600))
    n = t.mira()["torneos"][0]["id"]
    for u in (a, b, c):
        t.torneo(dict(apuntarse=True), u, n)
    assert ve() == [[[[a, 90]], None], [[[b, 89]], None], [[[c, 88]], None]]                     # hasta que se cierra, solo el propio
    t.torneo(dict(cerrar=True), None, n)
    todos = [[a, 90], [b, 89], [c, 88]]
    assert ve() == [[todos, None], [todos, c], [todos, b]]                                       # el primero espera a su rival
    with t.db.tx() as k:
        k.execute("UPDATE jugadores SET estado=?", (json.dumps(envio(equipo=[mon(nivel=99)])["estado"]),))
    assert ve()[0][0] == todos
    t.torneo(dict(ronda=1, hueco=1, ganador=c, decidir=True), None, n)
    assert ve() == [[todos, c], [todos, None], [todos, a]]
    t.torneo(dict(cancelar=True), None, n)
    assert ve() == [[[], None]] * 3

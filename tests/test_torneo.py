"""SOT y torneos."""
import json, random

import pytest

from servidor import torneo as cuadro
from servidor.fuerza import estadisticas, sot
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
    m.mira = lambda: m.jefe.get(f"/api/lockes/{m.id}").json()
    return m


@pytest.mark.parametrize("n", [2, 3, 4, 5, 6, 7, 8, 9, 13, 16, 17, 33, 64])
def test_torneo_entero(t, n):
    ids = t.llena(n)
    d = t.mira()
    assert [j["id"] for j in d["jugadores"]][:n] == ids and [j["sot"] for j in d["jugadores"]][:n] == sorted((j["sot"] for j in d["jugadores"][:n]), reverse=True)
    revueltos = random.sample(ids, n)
    assert t.torneo(dict(jugadores=revueltos)).status_code == 200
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
    assert t.torneo(dict(jugadores=[a, b]), a).status_code == 403
    assert t.torneo(dict(jugadores=[a])).status_code == 409 and t.torneo(dict(jugadores=[a, a])).status_code == 409 and t.torneo(dict(jugadores=[a, 9999])).status_code == 409
    assert t.torneo(dict(jugadores=[a, b, t.ana_id])).status_code == 409                 # ana no tiene equipo
    assert t.torneo(dict(jugadores=[a, b, c, d])).status_code == 200
    assert t.torneo(dict(jugadores=[a, b])).status_code == 409                           # uno cada vez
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
    t.torneo(dict(jugadores=[a, b]))
    n = t.mira()["torneos"][0]["id"]
    for malo in ({}, dict(cancelar=False), dict(ronda=1), dict(ronda=1, hueco=0), dict(ronda=1, hueco=0, ganador=a, cancelar=True), dict(cancelar=True, decidir=True), dict(ronda=0, hueco=0, ganador=a), dict(ronda=1, hueco=0, ganador="1")):
        assert t.torneo(malo, None, n).status_code == 400, malo
    assert t.torneo(dict(cancelar=True), a, n).status_code == 403
    assert t.torneo(dict(cancelar=True), None, n + 1).status_code == 404
    assert t.nuevo().post(f"/api/lockes/{t.id}/torneo/{n}", json=dict(cancelar=True)).status_code == 401
    assert t.torneo(dict(cancelar=True), None, n).status_code == 200 and t.mira()["torneos"] == []
    assert t.torneo(dict(ronda=1, hueco=0, ganador=a), a, n).status_code == 404
    assert t.torneo(dict(jugadores=[a, b])).status_code == 200                           # se puede empezar otro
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

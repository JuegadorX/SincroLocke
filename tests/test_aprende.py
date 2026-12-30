"""Movimientos por nivel y evoluciones de cada ROM."""
import io, json, sys

import pytest

from servidor import aprende, gestion
from servidor.fuerza import estadisticas
from test_servidor import m, mon  # noqa: F401

SHA, OTRA = "a" * 64, "b" * 64


def ficha(sha=SHA, **k):
    d = dict(final_sha=sha, movs=[[] for _ in range(508)], evos=[[] for _ in range(494)],
             ataques=[[13, 1, 90, 100, 15, 10, "Puede paralizar."] for _ in range(468)], habilidades=["Hace algo."] * 124)
    d["movs"][92], d["movs"][93], d["movs"][94] = [[1, 95], [5, 122]], [[1, 1], [25, 2]], [[1, 3]]
    d["evos"][92], d["evos"][93] = [[4, 25, 93]], [[5, 0, 94]]
    d["movs"][386], d["movs"][497] = [[1, 10]], [[1, 11]]
    return d | k


def test_familia():
    d = ficha()
    assert [(x["especie"], x["evos"]) for x in aprende.familia(d, 92, 0, 100)] == [(92, [[4, 25, 93]]), (93, [[5, 0, 94]]), (94, [])]
    assert [x["especie"] for x in aprende.familia(d, 94, 0, 100)] == [94]
    assert aprende.familia(d, 386, 2, 100)[0]["movs"] == [[1, 11]] and aprende.familia(d, 386, 31, 100)[0]["movs"] == [[1, 10]]
    d["evos"][94] = [[4, 1, 92]]                          # un círculo no lo deja colgado
    assert len(aprende.familia(d, 92, 0, 100)) == 3


def test_lo_que_falta_es_un_misterio():
    f = aprende.familia(ficha(), 92, 0, 5)
    assert [x["movs"] for x in f] == [[[1, 95], [5, 122]], [[1, 1], [25, 0]], [[1, 3]]]
    assert aprende.familia(ficha(), 92, 0, 4)[0]["movs"] == [[1, 95], [5, 0]]


def test_cada_uno_la_de_su_rom(m):
    with m.db.tx() as c:
        for u, s in ((m.ana_id, SHA), (1, OTRA)):
            c.execute("INSERT INTO roms(locke,usuario,parche,parche_sha,base_sha,final_sha,final_tam) VALUES(?,?,'x','x','x',?,1)", (m.id, u, s))
        for u, nivel in ((m.ana_id, 5), (1, 8)):
            equipo = [mon("0000000a", especie=92, nivel=nivel), mon("0000000b", especie=92, huevo=True)]
            c.execute("DELETE FROM jugadores WHERE locke=? AND usuario=?", (m.id, u))
            c.execute("INSERT INTO jugadores(locke,usuario,estado,cajas) VALUES(?,?,?,?)", (m.id, u, json.dumps(dict(equipo=equipo)), json.dumps([dict(nombre="CAJA 1", mons=[mon("0000000c", especie=93, nivel=30)])])))
    ruta = f"/api/lockes/{m.id}/aprende"
    assert m.ana.get(f"{ruta}/{m.ana_id}/0000000a").json()["familia"] == []
    assert m.ana.get(f"{ruta}/{m.ana_id}").json() == dict(ataques=[], habilidades=[])
    assert m.ana.post(ruta, json=ficha()).status_code == 403
    assert m.jefe.post(ruta, json=ficha("c" * 64)).status_code == 404
    otra = ficha(OTRA)
    otra["movs"][92] = [[9, 9]]
    assert m.jefe.post(ruta, json=ficha()).status_code == 200 and m.jefe.post(ruta, json=otra).status_code == 200
    mia = m.ana.get(f"{ruta}/{m.ana_id}/0000000a").json()["familia"]
    assert [x["movs"] for x in mia] == [[[1, 95], [5, 122]], [[1, 1], [25, 0]], [[1, 3]]]      # el de nivel 25 no se dice
    assert m.ana.get(f"{ruta}/{m.ana_id}/0000000c").json()["familia"][0]["movs"] == [[1, 1], [25, 2]]       # en la caja, a nivel 30
    assert m.ana.get(f"{ruta}/1/0000000a").json()["familia"][0]["movs"] == [[9, 0]]
    assert m.lanz.get(f"{ruta}/{m.ana_id}/0000000a").json()["familia"] == mia
    assert m.ana.get(f"{ruta}/{m.ana_id}/0000000b").status_code == 404 and m.ana.get(f"{ruta}/{m.ana_id}/0000000d").status_code == 404
    with m.db.tx() as c:
        c.execute("UPDATE roms SET gen=9 WHERE usuario=?", (m.ana_id,))
        c.execute("UPDATE roms SET gen=0 WHERE usuario=1")                  # estadísticas base al azar: no se inventan
    assert m.ana.get(f"{ruta}/{m.ana_id}/0000000a").json()["estadisticas"] == [20, 8, 8, 13, 13, 8]      # 20 PS: los que dice el juego
    assert estadisticas(mon(especie=92), 9) == [18, 8, 8, 13, 13, 8]
    assert m.ana.get(f"{ruta}/{m.ana_id}/0000000d").status_code == 404
    assert m.ana.get(f"{ruta}/1/0000000a").json()["estadisticas"] is None
    s = m.ana.get(f"{ruta}/1").json()
    assert s["ataques"][85] == [13, 1, 90, 100, 15, 10, "Puede paralizar."] and len(s["habilidades"]) == 124
    assert m.nuevo().get(f"{ruta}/1/0000000a").status_code == 401 and m.nuevo().get(f"{ruta}/1").status_code == 401
    m.mete(m.ana_id, False)
    assert m.ana.get(f"{ruta}/1/0000000a").status_code == 404 and m.ana.get(f"{ruta}/1").status_code == 404


def test_datos_raros(m):
    ruta = f"/api/lockes/{m.id}/aprende"
    for malo in (ficha(movs=[]), ficha(evos=[[]] * 493), ficha(sha="x"), ficha(movs=[[[1, 468]]] + [[]] * 507), ficha(movs=[[[1]]] + [[]] * 507), ficha(evos=[[[4, 1, 494]]] + [[]] * 493), ficha(sobra=1), ficha(ataques=[]), ficha(ataques=[[18, 1, 90, 100, 15, 10, ""]] * 468), ficha(ataques=[[1, 1, 90, 100, 15, 10]] * 468), ficha(habilidades=["a\u202eb"] * 124), ficha(habilidades=["a" * 201] * 124), []):
        assert m.jefe.post(ruta, json=malo).status_code == 400


def test_desde_la_terminal(m, monkeypatch, capsys):
    def entra(d):
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(d)))
        monkeypatch.setattr(sys, "argv", ["gestion", "aprende"])
        monkeypatch.setenv("SINCROLOCKE_DATOS", str(m.dir))
        gestion.main()
    for malo in (b"", b"{", b"{}", json.dumps([ficha(), dict()]).encode()):
        with pytest.raises(SystemExit):
            entra(malo)
    assert m.db.todo("SELECT * FROM aprende") == []
    with m.db.tx() as c:
        c.execute("INSERT INTO roms(locke,usuario,parche,parche_sha,base_sha,final_sha,final_tam) VALUES(?,1,'x','x','x',?,1)", (m.id, SHA))
    entra(json.dumps([ficha(OTRA)]).encode())
    assert "Faltan los de 1" in capsys.readouterr().out
    entra(json.dumps([ficha(), ficha(OTRA)]).encode())
    assert "Están los de todas" in capsys.readouterr().out and len(m.db.todo("SELECT * FROM aprende")) == 2


def test_los_gritos_estan_permitidos(m):
    for r in ("/", "/jugar/"):
        assert "media-src https://raw.githubusercontent.com/PokeAPI/;" in m.ana.get(r).headers["content-security-policy"]

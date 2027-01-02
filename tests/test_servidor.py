import copy, hashlib, json, sqlite3, time

import pytest
from starlette.testclient import TestClient

from servidor.app import MAPAS, crear_app
from servidor.db import Base
from servidor.seguridad import cifrar_clave

X = {"X-Sincrolocke": "1"}
CLAVE = "una-clave-de-prueba"


def mon(uid="00000001", **k):
    return dict(dict(uid=uid, especie=152, mote="CHIKORITA", nivel=5, exp=135, ps=20, ps_max=20, estado=0, objeto=0, habilidad=65,
                     naturaleza=3, movs=[33, 45], ivs=[1] * 6, evs=[0] * 6, shiny=False, huevo=False, genero=0, forma=0, lugar=126, nivel_captura=5), **k)


def envio(tiempo=100, seguido=True, sucesos=(), equipo=None, **k):
    return dict(seguido=seguido, trucos=False, sucesos=list(sucesos), estado=dict(
        dict(nombre="PRUEBA", entrenador=7, medallas=0, dinero=3000, tiempo=tiempo, mapa=33, bolas=5, en_combate=False,
             equipo=[mon()] if equipo is None else equipo), **k))


def salvaje(uid="0000000a", mapa=33, bolas=5, clase=0, **k):
    return dict(tipo="encuentro", mapa=mapa, mon=mon(uid, especie=163, **k), bolas=bolas, clase=clase)


@pytest.fixture
def m(tmp_path):
    app = crear_app(str(tmp_path), ["testserver"])
    db = app.app.state.db
    with db.tx() as c:
        c.execute("INSERT INTO usuarios(nombre,clave,admin,creado) VALUES('jefe',?,1,0)", (cifrar_clave(CLAVE),))

    class M:
        nuevo = staticmethod(lambda **k: TestClient(app, base_url="https://testserver", headers=X, **k))
    M.app, M.db, M.dir = app, db, tmp_path
    M.jefe = M.nuevo()
    assert M.jefe.post("/api/entrar", json=dict(usuario="jefe", clave=CLAVE)).status_code == 200
    M.ana = M.nuevo()
    r = M.ana.post("/api/registro", json=dict(usuario="ana", clave=CLAVE))
    assert r.status_code == 200 and r.json()["admin"] is False
    M.ana_id = r.json()["id"]
    M.id = M.jefe.post("/api/lockes", json=dict(nombre="Prueba", desde_bolas=True)).json()["id"]
    M.mete = staticmethod(lambda u, dentro=True: M.jefe.post(f"/api/lockes/{M.id}/miembros", json=dict(usuario=u, dentro=dentro)).status_code)
    assert M.mete(M.ana_id) == 200
    M.lanz = M.nuevo()
    M.lanz.headers["Authorization"] = "Bearer " + M.lanz.post("/api/cliente/entrar", json=dict(usuario="ana", clave=CLAVE)).json()["token"]
    M.manda = staticmethod(lambda d: M.lanz.post(f"/api/cliente/lockes/{M.id}/datos", json=d))
    M.ver = staticmethod(lambda: M.ana.get(f"/api/lockes/{M.id}").json())
    M.tipos = staticmethod(lambda: [h["tipo"] for h in reversed(M.ver()["historial"])])
    return M


# --- acceso ---

def test_sin_cuenta_no_se_ve_nada(m):
    n = m.nuevo()
    for r in ("/api/yo", "/api/lockes", f"/api/lockes/{m.id}", f"/api/lockes/{m.id}/parche", f"/api/lockes/{m.id}/directo", f"/api/lockes/{m.id}/cajas/1"):
        assert n.get(r).status_code == 401, r
    assert n.post(f"/api/cliente/lockes/{m.id}/datos", json=envio()).status_code == 401


def test_solo_el_admin_administra(m):
    assert m.ana.get(f"/api/lockes/{m.id}/miembros").status_code == 403
    assert m.ana.post(f"/api/lockes/{m.id}/miembros", json=dict(usuario=m.ana_id, dentro=True)).status_code == 403
    assert m.ana.post("/api/lockes", json=dict(nombre="x", desde_bolas=True)).status_code == 403
    assert m.ana.put(f"/api/lockes/{m.id}/parche", content=b"SLKP1\nx").status_code == 403
    assert m.ana.post(f"/api/lockes/{m.id}/anular", json=dict(tipo="muerte", id=1, motivo="porque sí")).status_code == 403


def test_token_de_la_app_no_abre_la_web_ni_al_reves(m):
    t = m.lanz.headers["Authorization"][7:]
    assert m.nuevo(cookies={"__Host-sincrolocke": t}).get("/api/yo").status_code == 401
    c = m.ana.cookies["__Host-sincrolocke"]
    assert m.nuevo().post(f"/api/cliente/lockes/{m.id}/datos", json=envio(), headers={"Authorization": "Bearer " + c}).status_code == 401


def test_registro_valida(m):
    p = lambda **k: m.nuevo().post("/api/registro", json=dict(dict(usuario="luis", clave=CLAVE), **k)).status_code
    assert [p(clave="corta"), p(usuario="<b>"), p(usuario="ANA"), p(admin=True), p(admin=1), p()] == [400, 400, 409, 400, 400, 200]
    assert [f["nombre"] for f in m.db.todo("SELECT nombre FROM usuarios WHERE admin=1")] == ["jefe"]


def test_registro_con_limites(m, monkeypatch):
    p = lambda i: m.nuevo().post("/api/registro", json=dict(usuario=f"bot{i}", clave=CLAVE)).status_code
    monkeypatch.setattr("servidor.app.MAX_CUENTAS", 4)
    assert [p(1), p(2), p(3)] == [200, 200, 403]
    assert 429 in [p(9) for _ in range(8)]


def test_sin_estar_en_el_locke_no_se_ve(m):
    eva = m.nuevo()
    n = eva.post("/api/registro", json=dict(usuario="eva", clave=CLAVE)).json()["id"]
    lanz = m.nuevo()
    lanz.headers["Authorization"] = "Bearer " + lanz.post("/api/cliente/entrar", json=dict(usuario="eva", clave=CLAVE)).json()["token"]
    rutas = [f"/api/lockes/{m.id}{x}" for x in ("", "/parche", "/directo", f"/cajas/{m.ana_id}")]
    envia = lambda: lanz.post(f"/api/cliente/lockes/{m.id}/datos", json=envio()).status_code
    assert eva.get("/api/lockes").json() == lanz.get("/api/lockes").json() == []
    assert [eva.get(r).status_code for r in rutas] == [404] * 4 and envia() == 404
    assert m.mete(n) == 200 and m.mete(n) == 200
    assert [x["id"] for x in eva.get("/api/lockes").json()] == [x["id"] for x in lanz.get("/api/lockes").json()] == [m.id]
    assert [j["nombre"] for j in eva.get(f"/api/lockes/{m.id}").json()["jugadores"]] == ["ana", "eva", "jefe"]
    assert envia() == 200
    assert m.mete(n, False) == 200                                  # fuera otra vez: no ve nada, pero lo suyo queda
    assert eva.get(f"/api/lockes/{m.id}").status_code == 404 and envia() == 404
    assert "eva" in [j["nombre"] for j in m.ver()["jugadores"]]


def test_miembros(m):
    f = lambda: {u["nombre"]: u["dentro"] for u in m.jefe.get(f"/api/lockes/{m.id}/miembros").json()["cuentas"]}
    assert f() == {"ana": 1, "jefe": 1} and set(m.jefe.get(f"/api/lockes/{m.id}/miembros").json()["cuentas"][0]) == {"id", "nombre", "dentro", "rom"}
    yo = m.jefe.get("/api/yo").json()["id"]
    assert [m.mete(999), m.mete("1"), m.mete(yo, 1), m.mete(yo, False)] == [404, 400, 400, 200] and f() == {"ana": 1, "jefe": 0}
    assert m.jefe.get(f"/api/lockes/{m.id}").status_code == 200     # el administrador ve aunque no juegue
    lanz = m.nuevo()
    lanz.headers["Authorization"] = "Bearer " + lanz.post("/api/cliente/entrar", json=dict(usuario="jefe", clave=CLAVE)).json()["token"]
    assert lanz.get("/api/lockes").json() == [] and lanz.post(f"/api/cliente/lockes/{m.id}/datos", json=envio()).status_code == 403


def test_actualizar_una_base_antigua(m):
    from servidor.db import Base
    m.manda(envio())
    with m.db.tx() as c:
        c.execute("DROP TABLE miembros")
        c.execute("DROP TABLE roms")
        c.execute("ALTER TABLE lockes DROP COLUMN gen")
        c.execute("ALTER TABLE lockes DROP COLUMN publico")
        c.execute("ALTER TABLE encuentros DROP COLUMN repetido")
        c.execute("ALTER TABLE jugadores DROP COLUMN devolver")
        c.execute("CREATE TABLE invitaciones(huella TEXT PRIMARY KEY, caduca INTEGER NOT NULL, usada_por INTEGER REFERENCES usuarios(id))")
        c.execute("INSERT INTO invitaciones VALUES('x',1,?)", (m.ana_id,))
        c.execute("INSERT INTO usuarios(nombre,clave,creado) VALUES('mirona','x',0)")
    q = "SELECT u.nombre FROM miembros m JOIN usuarios u ON u.id=m.usuario ORDER BY 1"
    b = Base(str(m.dir))
    assert b.todo("SELECT gen,publico FROM lockes") == [{"gen": None, "publico": 0}] and b.todo("SELECT * FROM roms") == [] and b.todo("SELECT repetido FROM encuentros") == []
    assert [f["nombre"] for f in b.todo(q)] == ["ana", "jefe"] and len(b.todo("SELECT * FROM historial")) == 1
    with b.tx() as c:
        c.execute("DELETE FROM miembros")
    assert Base(str(m.dir)).todo(q) == []                           # solo la primera vez


def test_borrar_cuentas_que_sobran(m, monkeypatch):
    from servidor import gestion
    m.nuevo().post("/api/registro", json=dict(usuario="bot", clave=CLAVE))
    monkeypatch.setenv("SINCROLOCKE_DATOS", str(m.dir))
    for n in ("bot", "ana", "jefe", "nadie"):
        monkeypatch.setattr("sys.argv", ["gestion", "borrar", n])
        with pytest.raises(SystemExit) as e:
            gestion.main()
        assert (e.value.code is None) == (n == "bot")
    assert [f["nombre"] for f in m.db.todo("SELECT nombre FROM usuarios ORDER BY nombre")] == ["ana", "jefe"]


def test_texto_imposible_de_codificar(m):
    malo = {"content-type": "application/json"}
    for ruta, d in (("/api/entrar", '{"usuario":"\\ud800","clave":"x"}'), ("/api/entrar", '{"usuario":"ana","clave":"\\ud800"}'),
                    ("/api/registro", '{"usuario":"eva","clave":"una-clave-\\ud800"}')):
        assert m.nuevo().post(ruta, content=d, headers=malo).status_code == 400


def test_cookie_segura_y_secretos_no_guardados(m):
    r = m.nuevo().post("/api/entrar", json=dict(usuario="ana", clave=CLAVE))
    c = r.headers["set-cookie"].lower()
    assert all(x in c for x in ("__host-", "httponly", "secure", "samesite=strict"))
    crudo = b"".join(p.read_bytes() for p in m.dir.glob("sincrolocke.db*"))
    assert CLAVE.encode() not in crudo and r.cookies["__Host-sincrolocke"].encode() not in crudo


def test_salir_mata_la_sesion(m):
    c = m.ana.cookies["__Host-sincrolocke"]
    m.ana.post("/api/salir", json={})
    assert m.nuevo(cookies={"__Host-sincrolocke": c}).get("/api/yo").status_code == 401


def test_csrf_host_y_cabeceras(m):
    cuerpo = dict(nombre="x", desde_bolas=True)
    sin = m.nuevo(cookies=m.jefe.cookies)
    del sin.headers["X-Sincrolocke"]
    assert sin.post("/api/lockes", json=cuerpo).status_code == 403
    assert m.jefe.post("/api/lockes", json=cuerpo, headers={"Origin": "https://malo.example"}).status_code == 403
    assert m.jefe.post("/api/lockes", json=cuerpo, headers={"Origin": "https://testserver"}).status_code == 200
    assert m.jefe.get("/api/yo", headers={"Host": "malo.example"}).status_code == 403
    r = m.jefe.get("/")
    assert "script-src 'self'" in r.headers["content-security-policy"] and r.headers["x-frame-options"] == "DENY"


def test_el_lanzador_antiguo_ya_no_entra(m):
    """Se juega solo en el navegador. El exe que hubo hasta la 1.12 no decía qué programa era; cualquier navegador sí."""
    del m.lanz.headers["user-agent"]
    r = [m.lanz.get("/api/lockes"), m.manda(envio()), m.lanz.post(f"/api/cliente/lockes/{m.id}/partida", json={})]
    assert [x.status_code for x in r] == [403] * 3 and all("navegador" in x.json()["error"] for x in r)
    assert m.ana.get("/api/lanzador").status_code == 404


def test_fuerza_bruta(m):
    n = m.nuevo()
    r = [n.post("/api/entrar", json=dict(usuario="ana", clave="mala-mala-mala")).status_code for _ in range(16)]
    assert r[0] == 401 and r[-1] == 429


def test_rutas_raras(m):
    for r in ("/../db.py", "/%2e%2e/db.py", "/..%2fdb.py", "/..%5cdb.py", "/api/lockes/999"):
        assert m.ana.get(r).status_code == 404, r


# --- parche ---

def test_parche(m):
    d = b"SLKP1\n" + b"z" * 1000
    cab = {"X-Base": "a" * 64, "X-Final": "b" * 64, "X-Tam": "1000"}
    u = f"/api/lockes/{m.id}/parche"
    assert m.ana.get(u).status_code == 404
    assert m.jefe.put(u, content=b"POKEMON HG", headers=cab).status_code == 400
    assert m.jefe.put(u, content=d, headers=dict(cab, **{"X-Base": "../x"})).status_code == 400
    assert not list((m.dir / "parches").iterdir())
    assert m.jefe.put(u, content=d, headers=cab).status_code == 200
    assert m.jefe.put(u, content=d + b"2", headers=cab).status_code == 200
    assert len(list((m.dir / "parches").iterdir())) == 1
    assert m.lanz.get(u).content == d + b"2"
    assert m.lanz.get("/api/lockes").json()[0]["parche_sha"] == hashlib.sha256(d + b"2").hexdigest()
    m.manda(envio())
    assert m.jefe.put(u, content=d, headers=cab).status_code == 409


def test_una_rom_por_jugador(m):
    u, base = f"/api/lockes/{m.id}", "a" * 64
    sube = lambda n, b=base, **k: m.jefe.post(u + "/roms", content=b"SLKP1\n" + n.encode(), headers={"X-Base": b, "X-Final": hashlib.sha256(n.encode()).hexdigest(), "X-Tam": "1000", "X-Gen": "9", **k}).status_code
    estado = lambda: (lambda r: ({c["nombre"]: c["rom"] for c in r["cuentas"]}, r["libres"], r["comun"]))(m.jefe.get(u + "/miembros").json())
    ficheros = lambda: len(list((m.dir / "parches").iterdir()))
    assert m.ana.post(u + "/roms", content=b"SLKP1\nx").status_code == 403
    assert m.lanz.get("/api/lockes").json()[0]["final_sha"] is None and m.lanz.get(u + "/parche").status_code == 404
    assert [sube("uno"), sube("uno"), sube("dos"), sube("tres")] == [200] * 4 and ficheros() == 3         # la repetida no cuenta
    assert [sube("x", "b" * 64), sube("x", **{"X-Gen": "12"}), sube("x", **{"X-Gen": "-1"})] == [409, 400, 400] and ficheros() == 3
    assert estado() == ({"ana": 1, "jefe": 1}, 1, False)
    # cada uno recibe la suya, y siempre la misma
    otro = m.nuevo()
    otro.headers["Authorization"] = "Bearer " + otro.post("/api/cliente/entrar", json=dict(usuario="jefe", clave=CLAVE)).json()["token"]
    a, b = m.lanz.get(u + "/parche").content, otro.get(u + "/parche").content
    assert a != b and a == m.lanz.get(u + "/parche").content
    l = m.lanz.get("/api/lockes").json()[0]
    assert (l["parche_sha"], l["final_sha"]) == (hashlib.sha256(a).hexdigest(), hashlib.sha256(a[6:]).hexdigest()) and l["final_sha"] != otro.get("/api/lockes").json()[0]["final_sha"]
    assert {j["nombre"]: (j["rom"], j["gen"]) for j in m.ver()["jugadores"]} == {"ana": (True, 9), "jefe": (True, 9)}
    assert "sha" not in m.ana.get(u).text
    # sacar a alguien libera su ROM solo si no ha jugado
    m.manda(envio())
    assert m.mete(m.ana_id, False) == 200 and estado()[1] == 1
    assert m.mete(m.ana_id) == 200 and m.lanz.get(u + "/parche").content == a
    n = [m.nuevo().post("/api/registro", json=dict(usuario=x, clave=CLAVE)).json()["id"] for x in ("eva", "luz")]
    assert m.mete(n[0]) == m.mete(n[1]) == 200 and estado() == ({"ana": 1, "eva": 1, "jefe": 1, "luz": 0}, 0, False)
    assert m.mete(n[0], False) == 200 and estado()[0]["luz"] == 1                                         # la de eva pasa a luz
    assert m.mete(n[0]) == 200 and estado()[0]["eva"] == 0 and sube("cuatro") == 200 and estado()[0]["eva"] == 1
    # los dos tipos de locke no se mezclan
    cab = {"X-Base": base, "X-Final": "c" * 64, "X-Tam": "1000"}
    assert m.jefe.put(u + "/parche", content=b"SLKP1\nz", headers=cab).status_code == 409
    v = f'/api/lockes/{m.jefe.post("/api/lockes", json=dict(nombre="Otro", desde_bolas=True)).json()["id"]}'
    assert m.jefe.put(v + "/parche", content=b"SLKP1\nz", headers=cab).status_code == 200
    assert m.jefe.post(v + "/roms", content=b"SLKP1\ny", headers=cab).status_code == 409


# --- reglas ---

def test_primer_encuentro_no_se_repite(m):
    m.manda(envio(sucesos=[salvaje("0000000a")]))
    m.manda(envio(110, sucesos=[salvaje("0000000b")]))
    e = m.ver()["encuentros"]
    assert [(x["uid"], x["lugar"], x["capturado"]) for x in e] == [("0000000a", 177, 0)]
    m.manda(envio(120, sucesos=[dict(tipo="captura", mapa=33, uid="0000000a")]))
    assert m.ver()["encuentros"][0]["capturado"] == 1
    assert m.tipos() == ["empieza", "encuentro", "captura"]


def test_no_cuentan_entrenadores_ni_sin_bolas(m):
    m.manda(envio(sucesos=[salvaje(clase=1), salvaje(clase=0x400), salvaje(bolas=0), salvaje(mapa=0)]))
    assert m.ver()["encuentros"] == []


def test_captura_del_segundo_avisa(m):
    m.manda(envio(sucesos=[salvaje("0000000a"), salvaje("0000000b"), dict(tipo="captura", mapa=33, uid="0000000b")]))
    assert m.tipos()[-1] == "aviso_captura_extra"


def test_muerte_una_vez_y_muerto_usado(m):
    s = dict(tipo="muerte", mapa=33, mon=mon(ps=0), rival=163)
    m.manda(envio(sucesos=[s, s]))
    m.manda(envio(110, equipo=[mon(ps=0)]))
    m.manda(envio(120, sucesos=[dict(tipo="activo", mapa=33, uid="00000001")]))
    assert len(m.ver()["muertes"]) == 1
    assert m.tipos() == ["empieza", "muerte", "aviso_muerto_usado"]


def test_tiempo(m):
    m.manda(envio(1000, seguido=False))
    m.manda(envio(990, seguido=False))        # cerró poco después de guardar
    m.manda(envio(980))                       # estado cargado sin cerrar
    m.manda(envio(600, seguido=False))        # partida antigua
    m.manda(envio(5000))                      # avance rápido o corte de red, sin dejar de vigilar
    m.manda(envio(9000, seguido=False))       # ha jugado por fuera
    m.manda(envio(9001, entrenador=8))
    assert m.tipos() == ["empieza", "reinicio", "aviso_atras", "aviso_atras", "aviso_hueco", "aviso_otra_partida"]


def test_vuelta_atras_vista_por_la_app(m):
    m.manda(envio(1000))
    m.manda(envio(1100, sucesos=[dict(tipo="atras", mapa=33, de=1010, a=700)]))   # ya ha adelantado otra vez al reloj
    m.manda(envio(900, sucesos=[dict(tipo="atras", mapa=33, de=1105, a=890)]))    # un solo aviso por vuelta
    assert m.tipos() == ["empieza", "aviso_atras", "aviso_atras"]


def test_historial_intocable(m):
    m.manda(envio(sucesos=[salvaje(), dict(tipo="muerte", mapa=33, mon=mon(ps=0), rival=1)]))
    for sql in ("DELETE FROM historial", "UPDATE historial SET datos='{}'", "DELETE FROM muertes", "UPDATE muertes SET especie=1",
                "DELETE FROM encuentros", "UPDATE encuentros SET uid='x'"):
        with pytest.raises(sqlite3.IntegrityError):
            m.db.con.execute(sql)


def test_anular_deja_rastro_y_libera_la_ruta(m):
    m.manda(envio(sucesos=[salvaje("0000000a")]))
    i = m.ver()["encuentros"][0]["id"]
    d = dict(tipo="encuentro", id=i, motivo="partida de prueba")
    assert m.jefe.post(f"/api/lockes/{m.id}/anular", json=d).status_code == 200
    assert m.jefe.post(f"/api/lockes/{m.id}/anular", json=d).status_code == 404
    m.manda(envio(110, sucesos=[salvaje("0000000b")]))
    assert m.ver()["encuentros"][0]["uid"] == "0000000b" and "anulado" in m.tipos()


def test_datos_falsos_rechazados(m):
    malos = []
    for cambio in (dict(tiempo=-1), dict(tiempo=1.5), dict(tiempo=True), dict(mapa=540), dict(nombre="x" * 9), dict(nombre="a\nb"),
                   dict(equipo=[mon()] * 7), dict(equipo=[mon(uid="' OR 1")]), dict(equipo=[mon(especie=494)]), dict(equipo=[mon(extra=1)]),
                   dict(equipo=[mon(ivs=[1] * 5)]), dict(equipo=[mon(movs="33")])):
        malos.append(m.manda(envio(**cambio)).status_code)
    d = envio()
    del d["sucesos"]
    malos += [m.manda(d).status_code, m.manda([]).status_code, m.manda("x").status_code, m.manda(envio(sucesos=[dict(tipo="x")])).status_code]
    assert set(malos) == {400}
    r = m.lanz.post(f"/api/cliente/lockes/{m.id}/datos", content=b"[" * 100000, headers={"Content-Type": "application/json"})
    assert r.status_code == 400
    assert [j["estado"] for j in m.ver()["jugadores"]] == [None, None]


def test_amistad_opcional(m):
    assert [m.manda(envio(equipo=[mon(**k)])).status_code for k in ({}, dict(amistad=255), dict(amistad=256), dict(belleza=170), dict(belleza=-1))] == [200, 200, 400, 200, 400]


def test_cajas_y_tamano(m):
    c = [dict(nombre="CAJA 1", mons=[{k: v for k, v in mon("000000%02x" % i).items() if k not in ("ps", "ps_max", "estado")} for i in range(30)])] * 18
    assert m.manda(dict(envio(), cajas=c)).status_code == 200
    ana = m.ver()["jugadores"][0]
    assert ana["conectado"] and len(m.ana.get(f"/api/lockes/{m.id}/cajas/{ana['id']}").json()) == 18
    r = m.lanz.post(f"/api/cliente/lockes/{m.id}/datos", content=b" " * (3 * 2**20), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


# --- jugar en el navegador ---

def test_solo_la_pagina_para_jugar_puede_ejecutar_el_emulador(m):
    n = m.nuevo()
    csp = lambda ruta: (r := n.get(ruta, follow_redirects=False), r.headers["content-security-policy"])
    assert (n.get("/jugar", follow_redirects=False).status_code, n.get("/jugar", follow_redirects=False).headers["location"]) == (308, "/jugar/")
    for ruta, tipo in (("/jugar/", "text/html"), ("/jugar/app.js", "javascript"), ("/jugar/emu/ds.js", "javascript"), ("/jugar/emu/ds.wasm", "application/wasm"),
                       ("/jugar/manifest.webmanifest", "application/manifest+json"), ("/jugar/icono-180.png", "image/png"), ("/jugar/emu/COPYING", "")):
        r, c = csp(ruta)
        assert r.status_code == 200 and tipo in r.headers["content-type"], ruta
        assert "'wasm-unsafe-eval'" in c and c.count("http") == 2 and all(s in c for s in ("img-src 'self' https://raw.githubusercontent.com/PokeAPI/;", "media-src https://raw.githubusercontent.com/PokeAPI/;")) and "unsafe-inline" not in c and "'unsafe-eval'" not in c
        assert r.headers["x-frame-options"] == "DENY" and r.headers["cache-control"] == "no-cache"
    for ruta in ("/", "/app.js", "/jugar", "/jugarx", "/api/yo", "/api/jugar/"):
        assert "wasm" not in csp(ruta)[1], ruta


# --- partidas guardadas ---

def test_la_partida_sigue_en_otro_dispositivo(m):
    P, sav = f"/api/cliente/lockes/{m.id}/partida", bytes(512 * 1024)
    movil = m.nuevo()
    movil.headers["Authorization"] = "Bearer " + movil.post("/api/cliente/entrar", json=dict(usuario="ana", clave=CLAVE)).json()["token"]
    abre = lambda c: c.post(P, json={}).json()
    sube = lambda c, tipo, d, turno, t=100: c.put(f"{P}/{tipo}", content=d, headers={"X-Turno": turno, "X-Tiempo": str(t)})
    a = abre(m.lanz)                             # entrar en el móvil no echa al ordenador
    assert (a["version"], a["partidas"]) == (0, {})
    assert sube(m.lanz, "sav", sav, a["turno"]).json() == dict(version=1)
    assert sube(m.lanz, "melonds", b"punto", a["turno"], 160).status_code == 404       # de cuando había lanzador
    assert sube(m.lanz, "web", b"punto", a["turno"], 160).json() == dict(version=2)
    assert sube(m.lanz, "web", b"punto 2", a["turno"], 220).json() == dict(version=3)
    assert len(list((m.dir / "partidas").iterdir())) == 2   # lo sustituido se borra
    mira = movil.get(P).json()                              # mirar no le quita el turno al ordenador
    assert "turno" not in mira and mira["version"] == 3
    assert sube(m.lanz, "web", b"punto 2", a["turno"], 220).json() == dict(version=4)
    b = abre(movil)
    assert b["version"] == 4 and {k: (x["version"], x["tiempo"]) for k, x in b["partidas"].items()} == dict(sav=(1, 100), web=(4, 220))
    assert movil.get(P + "/sav").content == sav and movil.get(P + "/web").content == b"punto 2"
    # el ordenador ya no puede pisar lo del móvil, ni con la partida ni con los datos
    assert sube(m.lanz, "sav", sav, a["turno"]).status_code == 409
    assert m.manda(dict(envio(), turno=a["turno"])).status_code == 409
    assert movil.post(f"/api/cliente/lockes/{m.id}/datos", json=dict(envio(), turno=b["turno"])).status_code == 200


def test_partidas_ajenas_o_malas(m):
    P = f"/api/cliente/lockes/{m.id}/partida"
    t = m.lanz.post(P, json={}).json()["turno"]
    sube = lambda tipo, d, turno=t, **k: m.lanz.put(f"{P}/{tipo}", content=d, headers={"X-Turno": turno, **k}).status_code
    assert [sube("sav", b"corta"), sube("sav", bytes(512 * 1024 + 1)), sube("web", b""), sube("web", bytes(12 * 2**20 + 1)), sube("otra", b"x"), sube("web", b"x", "0" * 32), sube("web", b"x", "../..")] == [400, 413, 400, 413, 404, 409, 400]
    assert sube("web", b"x") == 200
    assert m.ana.post(P, json={}).status_code == 401 and m.nuevo().get(P + "/web").status_code == 401        # la cookie de la web no vale
    eva = m.nuevo()
    eva.post("/api/registro", json=dict(usuario="eva", clave=CLAVE))
    eva.headers["Authorization"] = "Bearer " + eva.post("/api/cliente/entrar", json=dict(usuario="eva", clave=CLAVE)).json()["token"]
    assert eva.post(P, json={}).status_code == 404 and eva.get(P + "/web").status_code == 404
    jefe = m.nuevo()
    jefe.headers["Authorization"] = "Bearer " + jefe.post("/api/cliente/entrar", json=dict(usuario="jefe", clave=CLAVE)).json()["token"]
    assert jefe.get(P + "/web").status_code == 404         # ni el administrador ve la de otro
    assert len(list((m.dir / "partidas").iterdir())) == 1


def test_como_mucho_cinco_dispositivos(m):
    n = m.nuevo()
    fichas = [n.post("/api/cliente/entrar", json=dict(usuario="ana", clave=CLAVE)).json()["token"] for _ in range(5)]
    assert m.lanz.get("/api/lockes").status_code == 401     # el más antiguo se cierra
    assert all(n.get("/api/lockes", headers={"Authorization": "Bearer " + x}).status_code == 200 for x in fichas)


# --- lockes públicos ---

def test_locke_publico(m):
    u = f"/api/lockes/{m.id}"
    rom = lambda n: m.jefe.post(u + "/roms", content=b"SLKP1\n" + bytes([n]), headers={"X-Base": "a" * 64, "X-Final": f"{n:064x}", "X-Tam": "5"}).status_code
    cuenta = lambda n: (lambda c: (c, c.post("/api/registro", json=dict(usuario=n, clave=CLAVE)).json()["id"]))(m.nuevo())
    publico = lambda x, quien=m.jefe: quien.post(u + "/publico", json=dict(publico=x)).status_code
    (eva, eva_id), (leo, _), (bea, _) = cuenta("eva"), cuenta("leo"), cuenta("bea")
    entra = lambda c: c.post(u + "/unirse", json={}).status_code
    assert [rom(n) for n in range(4)] == [200] * 4                  # jefe y ana ya tienen la suya: quedan dos
    assert eva.get("/api/publicos").json() == [] and entra(eva) == 404          # privado: ni se ve ni se entra
    assert m.nuevo().get("/api/publicos").status_code == m.nuevo().post(u + "/unirse", json={}).status_code == 401
    assert [publico(True, eva), publico(1), publico(True)] == [403, 400, 200]
    assert eva.get("/api/publicos").json() == [dict(id=m.id, nombre="Prueba", jugadores=2, plazas=2)]
    assert eva.get(u).status_code == 404 and m.ana.get("/api/publicos").json() == []      # antes de entrar no se ve lo de dentro
    assert [entra(eva), entra(eva), eva.get(u).status_code, eva.get(u + "/parche").status_code] == [200, 404, 200, 200]
    lanz = m.nuevo()                                                # desde la app, con su token
    lanz.headers["Authorization"] = "Bearer " + lanz.post("/api/cliente/entrar", json=dict(usuario="leo", clave=CLAVE)).json()["token"]
    assert lanz.get("/api/publicos").json()[0]["plazas"] == 1 and entra(lanz) == 200
    assert bea.get("/api/publicos").json()[0]["plazas"] == 0 and entra(bea) == 409
    assert bea.get("/api/lockes").json() == []                      # sin plaza no se queda dentro a medias
    assert m.mete(eva_id, False) == 200
    assert eva.get("/api/publicos").json() == [] and entra(eva) == 404          # a quien sacan no vuelve solo
    assert entra(bea) == 200 and m.mete(eva_id) == 200 and publico(False) == 200
    assert m.db.todo("SELECT * FROM vetados") == [] and cuenta("luis")[0].get("/api/publicos").json() == []


def test_locke_publico_con_una_sola_rom(m):
    n = m.jefe.post("/api/lockes", json=dict(nombre="Abierto", desde_bolas=True, publico=True)).json()["id"]
    assert m.ana.get("/api/publicos").json() == []                  # sin ROM todavía no se ofrece
    m.jefe.put(f"/api/lockes/{n}/parche", content=b"SLKP1\nx", headers={"X-Base": "a" * 64, "X-Final": "b" * 64, "X-Tam": "5"})
    assert m.ana.get("/api/publicos").json() == [dict(id=n, nombre="Abierto", jugadores=1, plazas=None)]
    assert m.ana.post(f"/api/lockes/{n}/unirse", json={}).status_code == 200


def test_borrar_lockes(m, monkeypatch, capsys):
    from servidor import gestion
    dos = m.jefe.post("/api/lockes", json=dict(nombre="Bueno", desde_bolas=True)).json()["id"]
    for n, l in enumerate((m.id, dos)):
        m.jefe.post(f"/api/lockes/{l}/miembros", json=dict(usuario=m.ana_id, dentro=True))
        m.jefe.post(f"/api/lockes/{l}/roms", content=b"SLKP1\n" + bytes([n]), headers={"X-Base": "a" * 64, "X-Final": f"{n:064x}", "X-Tam": "5"})
        m.lanz.post(f"/api/cliente/lockes/{l}/datos", json=envio(sucesos=[salvaje(), dict(tipo="muerte", mapa=33, mon=mon("0000000b"), rival=16)]))
        t = m.lanz.post(f"/api/cliente/lockes/{l}/partida", json={}).json()["turno"]
        assert m.lanz.put(f"/api/cliente/lockes/{l}/partida/sav", content=bytes(512 * 1024), headers={"X-Turno": t}).status_code == 200
    ficheros = lambda: [len(list((m.dir / x).iterdir())) for x in ("parches", "partidas")]
    quedan = lambda: [f["id"] for f in m.db.todo("SELECT id FROM lockes ORDER BY id")]
    monkeypatch.setenv("SINCROLOCKE_DATOS", str(m.dir))

    def borra(respuesta, *ids):
        monkeypatch.setattr("sys.argv", ["gestion", "borrar-lockes", *map(str, ids)])
        monkeypatch.setattr("builtins.input", lambda _: respuesta)
        try:
            gestion.main()
        except SystemExit:
            return False
        return True
    antes = m.jefe.get(f"/api/lockes/{dos}").json()
    assert ficheros() == [2, 2] and not borra("sí", m.id) and not borra("BORRAR", m.id, 99) and not borra("BORRAR", "x") and quedan() == [m.id, dos]
    assert borra("BORRAR", m.id) and quedan() == [dos] and ficheros() == [1, 1]
    assert "Prueba: 2 jugadores, 1 encuentros, 1 muertes, 1 copias" in capsys.readouterr().out
    assert m.jefe.get(f"/api/lockes/{m.id}").status_code == 404 and m.manda(envio()).status_code == 404
    assert m.jefe.get(f"/api/lockes/{dos}").json() == antes and len(antes["muertes"]) == len(antes["encuentros"]) == 1
    for t in ("historial", "muertes", "encuentros"):                # lo del que queda sigue protegido
        with pytest.raises(sqlite3.IntegrityError), m.db.tx() as c:
            c.execute(f"DELETE FROM {t}")
    assert borra("BORRAR", dos) and quedan() == [] and ficheros() == [0, 0]
    assert m.jefe.post("/api/lockes", json=dict(nombre="Nuevo", desde_bolas=True)).json()["id"] == dos + 1      # los números no se repiten


# --- repetidos: si el primero es de una línea que ya tiene, puede pasar y cuenta el siguiente ---
# 163 Hoothoot y 164 Noctowl son de la misma línea; 161 Sentret, 16 Pidgey y 17 Pidgeotto, de otras

def cruce(uid, especie, mapa=33):
    s = salvaje(uid, mapa)
    s["mon"]["especie"] = especie
    return s


def rutas(m):
    return [(e["especie"], e["capturado"]) for e in m.ver()["encuentros"]], [(s["especie"], s["repetido"]) for s in m.ver()["saltados"]]


def test_repetido_se_puede_saltar(m):
    equipo = [mon(), mon("000000b1", especie=164), mon("000000b2", especie=17)]
    m.manda(envio(equipo=equipo))
    m.manda(envio(101, equipo=equipo, sucesos=[cruce("0000000a", 163)]))
    assert rutas(m) == ([(163, 0)], []) and m.ver()["encuentros"][0]["repetido"] == 164
    e = envio(102, equipo=equipo, sucesos=[cruce("0000000b", 16), cruce("0000000c", 161)])     # el segundo también lo está: vale el tercero
    m.manda(e)
    m.manda(e)                                                      # el mismo envío otra vez no cambia nada
    assert rutas(m) == ([(161, 0)], [(163, 164), (16, 17)])
    m.manda(envio(103, equipo=equipo, sucesos=[cruce("0000000d", 10), dict(tipo="captura", mapa=33, uid="0000000c")]))
    assert rutas(m)[0] == [(161, 1)] and not [t for t in m.tipos() if t.startswith("aviso_")]
    m.manda(envio(104, equipo=equipo, sucesos=[cruce("0000000e", 19), dict(tipo="captura", mapa=33, uid="0000000e")]))
    assert m.tipos()[-1] == "aviso_captura_extra"


def test_los_de_evento_van_aparte(m):
    ev = lambda uid, especie: dict(cruce(uid, especie), evento=True)
    coge = lambda uid: dict(tipo="captura", mapa=33, uid=uid)
    r = m.manda(envio(sucesos=[ev("000000e1", 242)], en_combate=True)).json()
    assert r["encuentro"]["evento"] is True and r["encuentro"]["especie"] == 242 and r["falta"]            # lo primero de la ruta es un evento: no la gasta
    r = m.manda(envio(101, sucesos=[cruce("0000000a", 163)], en_combate=True)).json()
    assert "evento" not in r["encuentro"]
    m.manda(envio(102, sucesos=[coge("0000000a")]))
    assert rutas(m) == ([(163, 1)], [])
    e = envio(103, sucesos=[ev("000000e2", 150), coge("000000e2")])                                        # y con la ruta ya ocupada no hay aviso
    m.manda(e)
    m.manda(e)
    assert [(x["especie"], x["capturado"]) for x in m.ver()["eventos"]] == [(242, 0), (150, 1)] and rutas(m) == ([(163, 1)], [])
    assert not [t for t in m.tipos() if t.startswith("aviso_")] and m.tipos().count("evento") == 2
    assert [h["datos"].get("evento") for h in m.ver()["historial"] if h["tipo"] == "captura"] == [True, None]
    m.manda(envio(104, sucesos=[dict(tipo="muerte", mapa=33, mon=mon("000000e2", especie=150, ps=0), rival=163)]))
    assert m.ver()["muertes"][0]["uid"] == "000000e2"
    m.manda(envio(105, equipo=[mon(), mon("000000e1", especie=242)]))                                       # aunque la captura solo se vea después, en el equipo
    assert [x["capturado"] for x in m.ver()["eventos"]] == [1, 1]
    m.manda(envio(106, sucesos=[cruce("000000e3", 151), coge("000000e3")]))                                 # una app de antes, que no lo dice: como siempre
    assert m.tipos()[-1] == "aviso_captura_extra"


def test_devolver_el_evento(m):
    pide = lambda quien=m.jefe, dar=True, u=None: quien.post(f"/api/lockes/{m.id}/evento", json=dict(usuario=u or m.ana_id, dar=dar)).status_code
    hecho = dict(tipo="devuelto", mapa=33, estaba=False)
    assert pide(m.ana) == 403 and pide() == 404 and pide(u=999) == 404
    assert m.manda(envio(sucesos=[hecho])).json()["devolver"] is False and "devuelto" not in m.tipos()       # nadie lo había pedido
    assert pide() == 200 and m.ver()["devolver"] == [m.ana_id] and m.manda(envio(101)).json()["devolver"] is True
    assert pide(dar=False) == 200 and m.ver()["devolver"] == [] and m.manda(envio(102)).json()["devolver"] is False
    assert pide() == 200
    assert m.manda(envio(103, sucesos=[hecho, hecho])).json()["devolver"] is False
    h = [x["datos"] for x in m.ver()["historial"] if x["tipo"] == "devuelto"]
    assert h == [dict(lugar=184, por="jefe", estaba=False)] and m.ver()["devolver"] == []
    mapa = next(i for i, x in enumerate(MAPAS) if x == 184)
    m.manda(envio(104, mapa=mapa, sucesos=[dict(cruce("000000e1", 242), mapa=mapa, evento=True), dict(tipo="captura", mapa=mapa, uid="000000e1")]))
    assert pide() == 409 and pide(dar=False) == 200


def test_repetido_capturado_o_primero_nuevo_no_dejan_pasar(m):
    equipo = [mon(), mon("000000b1", especie=164)]
    m.manda(envio(equipo=equipo))
    m.manda(envio(101, equipo=equipo, sucesos=[cruce("0000000a", 163), dict(tipo="captura", mapa=33, uid="0000000a"), cruce("0000000b", 161), dict(tipo="captura", mapa=33, uid="0000000b")]))
    assert rutas(m) == ([(163, 1)], []) and m.tipos()[-1] == "aviso_captura_extra"
    m.manda(envio(102, equipo=equipo, sucesos=[cruce("0000000c", 161, 34), cruce("0000000d", 16, 34)]))      # el primero no estaba repetido
    assert (161, 0) in rutas(m)[0] and rutas(m)[1] == []


def test_repetido_cuenta_los_muertos_y_no_los_huevos(m):
    m.manda(envio(equipo=[mon(), mon("000000b1", especie=164, huevo=True)]))
    m.manda(envio(101, sucesos=[dict(tipo="muerte", mapa=33, mon=mon("000000b2", especie=17, ps=0), rival=0)]))
    m.manda(envio(102, sucesos=[cruce("0000000a", 163), cruce("0000000b", 16, 34)]))
    assert [e["repetido"] for e in m.ver()["encuentros"]] == [None, 17]


def test_aclarar_un_aviso_antiguo(m):
    aclara = lambda i, quien=None: (quien or m.jefe).post(f"/api/lockes/{m.id}/repetido", json=dict(aviso=i))
    equipo = [mon(), mon("000000b1", especie=164)]
    m.manda(envio(equipo=equipo))
    m.manda(envio(101, equipo=equipo, sucesos=[cruce("0000000a", 163), cruce("0000000c", 16, 34)]))
    with m.db.tx() as c:                                            # como lo dejaba el servidor de antes
        c.execute("UPDATE encuentros SET repetido=NULL")
    nuevo, otro = mon("0000000b", especie=161, nivel=6, nivel_captura=4), mon("0000000d", especie=17)
    m.manda(envio(102, equipo=[*equipo, nuevo, otro], sucesos=[cruce("0000000b", 161), dict(tipo="captura", mapa=33, uid="0000000b"), dict(tipo="captura", mapa=34, uid="0000000d")]))
    a, b = [h["id"] for h in reversed(m.ver()["historial"]) if h["tipo"] == "aviso_captura_extra"]
    assert aclara(a, m.ana).status_code == 403 and aclara(9999).status_code == 404 and aclara(True).status_code == 400
    r = aclara(b)                                                   # el parecido lo consiguió después: no vale
    assert r.status_code == 409 and "No consta" in r.json()["error"]
    assert aclara(a).status_code == 200
    e = next(e for e in m.ver()["encuentros"] if e["uid"] == "0000000b")
    assert (e["especie"], e["nivel"], e["capturado"]) == (161, 4, 1) and rutas(m)[1] == [(163, 164)]
    d = m.ver()["historial"][0]
    assert d["tipo"] == "repetido" and d["datos"] == dict(aviso=a, lugar=e["lugar"], especie=163, tenia=164, cual=161, por="jefe")
    assert aclara(a).status_code == 409 and len(rutas(m)[1]) == 1


def test_pase_de_la_web_a_la_app(m):
    r = m.ana.post("/api/cliente/pase")
    assert r.status_code == 200 and r.json()["nombre"] == "ana"
    app = m.nuevo(); app.headers["Authorization"] = "Bearer " + r.json()["token"]
    assert [x["id"] for x in app.get("/api/lockes").json()] == [m.id]
    assert app.post(f"/api/lockes/{m.id}/miembros", json=dict(usuario=m.ana_id, dentro=False)).status_code == 401      # sigue sin valer para administrar
    assert m.nuevo().post("/api/cliente/pase").status_code == 401 and app.post("/api/cliente/pase").status_code == 401      # hace falta la cookie
    sin = m.nuevo(); sin.cookies = m.ana.cookies; del sin.headers["X-Sincrolocke"]
    assert sin.post("/api/cliente/pase").status_code == 403
    for _ in range(8):
        m.ana.post("/api/cliente/pase")
    assert m.db.uno("SELECT count(*) n FROM sesiones WHERE tipo='cliente' AND usuario=?", m.ana_id)["n"] == 5


def test_novedades(m):
    x = m.nuevo().get("/novedades.json").json()
    numeros = [tuple(map(int, v["version"].split("."))) for v in x]
    assert numeros == sorted(set(numeros), reverse=True) and all(v["titulo"] and v["cambios"] and time.strptime(v["fecha"], "%Y-%m-%d") for v in x)


def test_dar_un_aviso_por_revisado(m):
    revisa = lambda i, quien=None, motivo="Fue sin querer": (quien or m.jefe).post(f"/api/lockes/{m.id}/revisar", json=dict(aviso=i, motivo=motivo)).status_code
    muere, usa = dict(tipo="muerte", mapa=33, mon=mon(), rival=16), dict(tipo="activo", mapa=33, uid="00000001")
    m.manda(envio(sucesos=[muere, usa]))
    h = m.ver()["historial"]
    a, muerte = [next(x["id"] for x in h if x["tipo"] == t) for t in ("aviso_muerto_usado", "muerte")]
    assert [revisa(a, m.ana), revisa(a, m.lanz), revisa(muerte), revisa(9999), revisa(a, motivo="")] == [403, 401, 404, 404, 400]
    assert revisa(a) == 200 and revisa(a) == 409
    v = m.ver()
    assert v["historial"][0]["datos"] == dict(aviso=a, por="jefe", motivo="Fue sin querer") and v["historial"][0]["usuario"] == m.ana_id
    assert a in [x["id"] for x in v["historial"]] and len(v["muertes"]) == 1          # el aviso y la muerte siguen ahí


def test_avisos_historicos_y_errores(m):
    """Los revisados siguen en el histórico; los que eran un error dejan de contar, pero no se borran."""
    pon = lambda d, quien=None: (quien or m.jefe).post(f"/api/lockes/{m.id}/revisar", json=dict(dict(motivo="Fue un fallo"), **d)).status_code
    cuenta = lambda: next(j["avisos"] for j in m.ver()["jugadores"] if j["id"] == m.ana_id)
    suyos = lambda quien=None: (quien or m.ana).get(f"/api/lockes/{m.id}/avisos/{m.ana_id}")
    m.manda(envio())
    assert cuenta() == dict(nuevos=0, total=0) and suyos().json() == []
    m.manda(envio(sucesos=[dict(tipo="muerte", mapa=33, mon=mon(), rival=16), dict(tipo="activo", mapa=33, uid="00000001")]))
    with m.db.tx() as c:
        for _ in range(2):
            c.execute("INSERT INTO historial(locke,usuario,momento,tipo,datos) VALUES(?,?,1,'aviso_trucos','{}')", (m.id, m.ana_id))
        for _ in range(160):                                                          # los empuja fuera de lo que enseña el historial
            c.execute("INSERT INTO historial(locke,usuario,momento,tipo,datos) VALUES(?,?,1,'reinicio','{\"de\":2,\"a\":1}')", (m.id, m.ana_id))
    assert cuenta() == dict(nuevos=3, total=3) and not any(x["tipo"].startswith("aviso") for x in m.ver()["historial"])
    a, b, c = [x["id"] for x in suyos().json()]
    assert suyos(m.nuevo()).status_code == 401 and suyos(m.lanz).status_code == 200
    assert pon(dict(aviso=a)) == 200 and cuenta() == dict(nuevos=2, total=3)
    assert pon(dict(aviso=b, error=True), m.ana) == 403 and pon(dict(aviso=b, error=1)) == 400
    assert pon(dict(aviso=b, error=True)) == 200 and cuenta() == dict(nuevos=1, total=2)
    assert pon(dict(aviso=b, error=True)) == pon(dict(aviso=b)) == 409
    assert pon(dict(aviso=a)) == 409 and pon(dict(aviso=a, error=True)) == 200 and cuenta() == dict(nuevos=1, total=1)      # también uno ya revisado
    x = {x["id"]: x["cierre"] for x in suyos().json()}
    assert x[a]["tipo"] == x[b]["tipo"] == "descartado" and x[a]["por"] == "jefe" and x[a]["motivo"] == "Fue un fallo" and x[c] is None


# --- nivel máximo de cada gimnasio ---

def gana(i, *niveles):
    return dict(tipo="medalla", mapa=33, medalla=i, equipo=[dict(uid=f"{n:08x}", especie=152, mote="CHIKO", nivel=x) for n, x in enumerate(niveles, 1)])


def test_topes_de_nivel(m):
    from servidor.app import TOPES
    assert [t["nivel"] for t in TOPES] == [13, 17, 19, 25, 31, 35, 34, 41, 54, 54, 53, 56, 50, 55, 59, 60, 50, 88]
    de = lambda t: [h["datos"] for h in reversed(m.ver()["historial"]) if h["tipo"] == t]
    m.manda(envio())
    m.manda(envio(101, medallas=1, sucesos=[gana(0, 13, 12)], equipo=[mon(nivel=15)]))        # subió en la pelea: vale
    assert de("medalla") == [dict(medalla=0, tope=13, maximo=13)] and de("aviso_nivel") == []
    m.manda(envio(102, medallas=3, sucesos=[gana(1, 18, 17, 20)]))
    assert de("aviso_nivel") == [dict(medalla=1, tope=17, mons=[dict(especie=152, mote="CHIKO", nivel=18), dict(especie=152, mote="CHIKO", nivel=20)])]
    m.manda(envio(103, medallas=3, sucesos=[gana(1, 5)]))                                      # repetirlo no lo limpia ni lo duplica
    assert len(de("medalla")) == 2 and len(de("aviso_nivel")) == 1
    m.manda(envio(104, medallas=7))                                                            # sin saber su equipo de antes: queda dicho, sin acusar
    m.manda(envio(105, medallas=7))
    assert de("medalla")[2:] == [dict(medalla=2, tope=19, maximo=None)] and len(de("aviso_nivel")) == 1
    for malo in (dict(gana(0, 5), medalla=16), dict(gana(0, 5), equipo=[dict(uid="00000001", especie=152, mote="A", nivel=5, ps=1)]), gana(0, *[5] * 7)):
        assert m.manda(envio(106, sucesos=[malo])).status_code == 400


# --- chat ---

def test_chat(m, monkeypatch):
    di = lambda c, **d: c.post(f"/api/lockes/{m.id}/chat", json=d)
    lee = lambda c=None: [(x["nombre"], x["texto"]) for x in (c or m.ana).get(f"/api/lockes/{m.id}").json()["mensajes"]]
    eva = m.nuevo()
    eva.post("/api/registro", json=dict(usuario="eva", clave=CLAVE))
    assert di(eva, texto="hola").status_code == 404 and di(m.nuevo(), texto="hola").status_code == 401
    assert [di(m.ana, **d).status_code for d in ({}, dict(texto=""), dict(texto="   "), dict(texto="x" * 401), dict(texto="a\nb"), dict(texto=3), dict(texto="a", borrar=1))] == [400] * 7
    assert [di(c, texto=t).status_code for c, t in ((m.ana, " <b>hola</b> "), (m.jefe, "buenas"), (m.lanz, "desde el móvil"))] == [200] * 3
    assert lee() == lee(m.lanz) == [("ana", "<b>hola</b>"), ("jefe", "buenas"), ("ana", "desde el móvil")]
    solo, todo = (m.lanz.get(f"/api/lockes/{m.id}{x}").json() for x in ("/chat", ""))          # el menú del juego pide solo el chat
    assert solo == dict(yo=todo["yo"], mensajes=todo["mensajes"], jugadores=sorted(({k: j[k] for k in ("id", "nombre", "color")} for j in todo["jugadores"]), key=lambda j: j["color"]))
    assert eva.get(f"/api/lockes/{m.id}/chat").status_code == 404 and m.nuevo().get(f"/api/lockes/{m.id}/chat").status_code == 401
    uno, dos, tres = [x["id"] for x in m.ver()["mensajes"]]
    assert di(m.ana, borrar=dos).status_code == 404 and di(m.ana, borrar=uno).status_code == di(m.jefe, borrar=tres).status_code == 200
    assert lee() == [("jefe", "buenas")]
    otro = m.jefe.post("/api/lockes", json=dict(nombre="Otro", desde_bolas=True)).json()["id"]
    assert m.jefe.post(f"/api/lockes/{otro}/chat", json=dict(borrar=dos)).status_code == 404 and m.jefe.get(f"/api/lockes/{otro}").json()["mensajes"] == []
    monkeypatch.setattr("servidor.app.MAX_MENSAJES", 2)
    for t in "abc":
        di(m.jefe, texto=t)
    assert lee() == [("jefe", "b"), ("jefe", "c")]
    assert 429 in [di(m.ana, texto="x").status_code for _ in range(25)]
    m.db.borrar_lockes([m.id])
    assert m.db.todo("SELECT * FROM mensajes") == []


def test_la_app_ve_el_locke_pero_no_administra(m):
    jefe = m.nuevo()
    jefe.headers["Authorization"] = "Bearer " + jefe.post("/api/cliente/entrar", json=dict(usuario="jefe", clave=CLAVE)).json()["token"]
    yo = m.jefe.get("/api/yo").json()["id"]
    assert jefe.get(f"/api/lockes/{m.id}").json()["yo"] == yo and m.lanz.get(f"/api/lockes/{m.id}/cajas/{m.ana_id}").json() == []
    m.ana.post(f"/api/lockes/{m.id}/chat", json=dict(texto="hola"))
    i = m.ver()["mensajes"][0]["id"]
    assert jefe.post(f"/api/lockes/{m.id}/chat", json=dict(borrar=i)).status_code == 404
    for r, d in (("anular", dict(tipo="muerte", id=1, motivo="porque")), ("repetido", dict(aviso=1)), ("miembros", dict(usuario=yo, dentro=False)), ("publico", dict(publico=True))):
        assert jefe.post(f"/api/lockes/{m.id}/{r}", json=d).status_code == 401, r
    m.mete(yo, False)
    assert jefe.get(f"/api/lockes/{m.id}").status_code == 404 and m.jefe.get(f"/api/lockes/{m.id}").status_code == 200


# --- pantalla en directo ---

def foto(x=b""):
    return b"\xff\xd8\xff" + x + b"\xff\xd9"


def test_directo_solo_entre_los_del_locke(m, monkeypatch):
    monkeypatch.setattr("servidor.app.ESPERA_MIRON", .05)
    monkeypatch.setattr("servidor.app.ESPERA_JUGADOR", .05)
    R, V, J = f"/api/cliente/lockes/{m.id}/pantalla", f"/api/lockes/{m.id}/pantalla/{m.ana_id}", {"Content-Type": "image/jpeg"}
    vivo = lambda: next(j["en_directo"] for j in m.ver()["jugadores"] if j["id"] == m.ana_id)
    assert m.jefe.get(V).status_code == 404 and vivo() is False
    assert m.lanz.post(R, json={}).json() == dict(mirando=[]) and vivo() is True
    m.lanz.put(R, content=foto(b"antes"), headers=J)                          # sin nadie mirando no se guarda
    assert m.jefe.get(V).status_code == 204
    assert m.lanz.put(R, content=foto(b"uno"), headers=J).json() == dict(mirando=["jefe"])
    r = m.jefe.get(V)
    assert r.content == b"\0\0\0\1\0" + foto(b"uno") and r.headers["content-type"] == "application/octet-stream" and r.headers["cache-control"] == "no-store"
    assert m.jefe.get(V + "?tras=1").status_code == 204
    m.lanz.put(R + "?pausa=1", content=foto(b"dos"), headers=J)
    assert m.jefe.get(V + "?tras=1").content == b"\0\0\0\2\1" + foto(b"dos")
    # ni con otra cuenta, ni sin ella, ni mandando otra cosa
    eva = m.nuevo()
    eva.post("/api/registro", json=dict(usuario="eva", clave=CLAVE))
    eva.headers["Authorization"] = "Bearer " + eva.post("/api/cliente/entrar", json=dict(usuario="eva", clave=CLAVE)).json()["token"]
    assert [eva.get(V).status_code, eva.post(R, json={}).status_code, eva.put(R, content=foto(), headers=J).status_code] == [404] * 3
    assert [m.nuevo().get(V).status_code, m.nuevo().post(R, json={}).status_code, m.ana.put(R, content=foto(), headers=J).status_code] == [401] * 3
    assert [m.lanz.put(R, content=c, headers=t).status_code for c, t in ((b"<svg>", J), (foto(), {"Content-Type": "text/html"}), (foto(bytes(80 * 1024)), J))] == [400, 400, 413]
    assert m.jefe.get(V + "?tras=x").status_code == 400
    # quien se va deja de contar, y al cerrar el juego se acaba
    ahora = time.monotonic()
    monkeypatch.setattr("servidor.pantallas.time.monotonic", lambda: ahora + 8)
    assert m.lanz.put(R, content=foto(b"tres"), headers=J).json() == dict(mirando=[])
    monkeypatch.setattr("servidor.pantallas.time.monotonic", lambda: ahora + 60)
    assert vivo() is False and m.jefe.get(V).status_code == 404


def test_directo_varias_pantallas_a_la_vez(monkeypatch):
    from servidor.pantallas import Pantallas
    monkeypatch.setattr("servidor.pantallas.MAX_MIRONES", 2)
    monkeypatch.setattr("servidor.pantallas.MAX_POR_MIRON", 3)
    x, u = Pantallas(), [dict(id=i, nombre=f"u{i}") for i in range(3)]
    p = [x.juega(1, 10 + i)[0] for i in range(4)]
    assert [x.mira(q, u[0]) for q in p] == [True, True, True, False] and x.mira(p[0], u[0])      # seguir con las que ya ve, siempre
    assert [x.mira(p[3], y) for y in u[1:]] == [True, False] and x.mira(p[0], u[1])              # el tope de gente no depende de cuántas ve cada uno
    ahora = time.monotonic()
    monkeypatch.setattr("servidor.pantallas.time.monotonic", lambda: ahora + 8)
    assert x.mira(p[3], u[2])                                                                    # quien se va deja sitio


def test_directo_empieza_en_cuanto_alguien_mira_y_con_tope(m, monkeypatch):
    import asyncio, httpx
    monkeypatch.setattr("servidor.pantallas.MAX_MIRONES", 1)
    m.lanz.post("/api/entrar", json=dict(usuario="ana", clave=CLAVE))
    R, V = f"/api/cliente/lockes/{m.id}/pantalla", f"/api/lockes/{m.id}/pantalla/{m.ana_id}"

    async def todo():
        def cliente(c):
            return httpx.AsyncClient(transport=httpx.ASGITransport(app=m.app), base_url="https://testserver", headers=dict(c.headers), cookies=c.cookies)
        async with cliente(m.lanz) as juega, cliente(m.jefe) as mira:
            t = time.monotonic()
            espera = asyncio.create_task(juega.post(R, json={}))
            await asyncio.sleep(.1)
            imagen = asyncio.create_task(mira.get(V))
            assert (await espera).json() == dict(mirando=["jefe"])
            assert (await juega.get(V)).status_code == 429                    # el tope es de todo el servidor
            await juega.put(R, content=foto(b"hola"), headers={"Content-Type": "image/jpeg"})
            assert (await imagen).content[5:] == foto(b"hola") and time.monotonic() - t < 2
    asyncio.run(todo())


# --- avisos mientras se juega y objetos para todos ---

def test_recuerda_la_ruta_que_falta(m):
    di = lambda **k: m.manda(envio(**k)).json()
    lugar = 177
    assert "falta" not in di(bolas=0)                                        # todavía no cuenta nada
    assert di()["falta"] == dict(hierba=True, repetido=None) and di()["lugar"] == lugar
    assert di(mapa=60)["falta"]["hierba"] is False                           # Pueblo Primavera: solo en el agua, la app mira si tiene caña
    assert "falta" not in di(mapa=61)                                        # dentro de casa
    r = di(sucesos=[salvaje("0000000a")], en_combate=True)
    assert r["encuentro"] == dict(uid="0000000a", especie=163, lugar=lugar, tenia=None) and "falta" not in r
    assert "encuentro" not in di(sucesos=[salvaje("0000000b")], en_combate=True)      # el segundo ya no cuenta
    assert "falta" not in di()                                               # se le escapó: allí ya no hay nada que recordar


def test_avisa_de_que_es_repetido_y_de_que_cuenta_el_siguiente(m):
    di = lambda **k: m.manda(envio(equipo=[mon(), mon("0000000c", especie=164)], **k)).json()
    di()
    assert di(sucesos=[salvaje("0000000a")], en_combate=True)["encuentro"]["tenia"] == 164         # Hoothoot, y ya tenía a Noctowl
    assert di()["falta"] == dict(hierba=True, repetido=164)
    otro = dict(salvaje("0000000d"), mon=mon("0000000d", especie=161))
    assert di(sucesos=[otro], en_combate=True)["encuentro"] == dict(uid="0000000d", especie=161, lugar=177, tenia=None)
    assert "falta" not in di()
    assert m.manda(dict(seguido=True, trucos=False, sucesos=[])).json() == {}                       # sin estado no hay nada que decir


def test_objetos_para_todos(m):
    def di(t, *dados, cajas=(), gastada=None, **k):
        suc = [dict(tipo="regalo", mapa=33, objeto=o, tiempo=x, prestada=o != 216) for o, x in dados]
        if gastada:
            suc.append(dict(tipo="gastada", mapa=33, objeto=417, tiempo=gastada))
        r = m.manda(dict(envio(t, sucesos=suc, **k), cajas=[dict(nombre="CAJA 1", mons=list(cajas))])).json()
        return r["dar"], r["prestada"]
    todo = ["repartir", "destello"]
    assert m.manda(envio(90)).json()["dar"] == []                            # aún no se sabe qué hay en el PC
    assert di(100) == (todo, None)
    assert di(110, (216, 105), (417, 105)) == ([], 417) == di(111, (216, 105), (417, 105))         # repetir el envío no lo duplica
    assert m.tipos().count("regalo") == 2
    assert di(103) == (todo, None) and di(120, (216, 118), (417, 118)) == ([], 417)                # ha vuelto a antes de recibirlos
    sabe = mon("0000000c", movs=[148], ps=0)
    vivo = [mon(), dict(sabe, ps=20)]
    assert di(130, gastada=129, equipo=vivo) == ([], None)                   # la 90 vuelve a su ataque
    assert di(125) == ([], 417) and di(131, gastada=131, equipo=vivo) == ([], None)                # ... salvo que vuelva a antes de gastarla
    assert di(140, equipo=[mon(), sabe]) == (["destello"], None)             # ha muerto el que sabía Destello
    assert di(150, (417, 145), cajas=[sabe]) == ([], 417) and di(160, gastada=155, cajas=[sabe]) == ([], None)      # una por cada muerto, no una cada vez que la gasta
    assert di(170, entrenador=8) == (todo, None)                             # partida nueva
    assert di(180, entrenador=8, equipo=[mon(objeto=216)]) == (["destello"], None)                 # ya lleva uno
    for malo in (dict(objeto=1), dict(objeto=420), dict(objeto=True), dict(tiempo=-1), dict(otro=1), dict(prestada=1)):
        assert m.manda(envio(190, sucesos=[dict(dict(tipo="regalo", mapa=33, objeto=216, tiempo=1, prestada=False), **malo)])).status_code == 400


def test_caramelos_por_medalla(m):
    def di(t, medallas, *dados, **k):
        suc = [dict(tipo="regalo", mapa=33, objeto=50, tiempo=x, prestada=False, cuantos=n) for n, x in dados]
        return m.manda(envio(t, medallas=medallas, sucesos=suc, **k)).json()["caramelos"]
    assert di(100, 0) == 0
    assert di(110, 0b101) == 20                                              # las que ya tenía también cuentan
    assert di(120, 0b101, (20, 115)) == 0 == di(121, 0b101, (20, 115))       # repetir el envío no lo duplica
    assert [h["datos"] for h in m.ver()["historial"] if h["tipo"] == "regalo"] == [dict(objeto=50, cuantos=20)]
    assert di(130, 0b111) == 10 and di(140, 0b111, (10, 135)) == 0           # una medalla más
    assert di(125, 0b101) == 0 and di(141, 0b111) == 10                      # vuelve a antes de la última: se le dan otra vez, y solo esos
    assert di(150, 0xFFFF) == 140
    assert di(160, 1, entrenador=8) == 10                                    # partida nueva
    r = m.manda(dict(envio(170, entrenador=8, medallas=1, sucesos=[dict(tipo="regalo", mapa=33, objeto=50, tiempo=165, prestada=False, cuantos=10)]), cajas=[dict(nombre="CAJA 1", mons=[])])).json()
    assert r["dar"] == ["repartir", "destello"] and r["caramelos"] == 0      # los caramelos no cuentan como los otros regalos
    for malo in (0, 161, True, "10"):
        assert m.manda(envio(180, sucesos=[dict(tipo="regalo", mapa=33, objeto=50, tiempo=1, prestada=False, cuantos=malo)])).status_code == 400


def test_intermedios():
    import json
    from servidor.app import WEB, TOPES
    I = json.load(open(f"{WEB}/tablas.json", encoding="utf8"))["intermedios"]
    assert I["2"] == [["Tu rival", "18", "Pueblo Azalea"]] and all(int(i) < len(TOPES) and len(x) == 3 for i, l in I.items() for x in l)


def test_huevos(m):
    abierto = lambda uid, especie=172, **k: mon(uid, especie=especie, nivel_captura=0, lugar=128, **k)
    huevos = lambda: [(x["usuario"], x["uid"], x["especie"], x["origen"]) for x in m.ver()["huevos"]]
    m.manda(envio(equipo=[mon(), mon("000000b1", especie=172, huevo=True, nivel_captura=0)]))
    assert huevos() == []                                                                                  # cerrado no se cuenta qué lleva
    m.manda(envio(101, equipo=[mon(), abierto("000000b1")]))
    assert huevos() == [(m.ana_id, "000000b1", 172, None)]
    assert [x["datos"] for x in m.ver()["historial"] if x["tipo"] == "huevo"] == [dict(uid="000000b1", especie=172, lugar=128, shiny=False)]
    assert m.manda(dict(envio(102, equipo=[mon(), abierto("000000b1", 25, origen=2014)]), cajas=[dict(nombre="CAJA 1", mons=[abierto("000000b2", 175, origen=2013)])])).status_code == 200
    assert huevos() == [(m.ana_id, "000000b1", 172, 2014), (m.ana_id, "000000b2", 175, 2013)]              # sigue siendo lo que salió, aunque haya evolucionado
    assert m.manda(dict(envio(103), cajas=[])).status_code == 200
    assert len(huevos()) == 2 and m.tipos().count("huevo") == 1                                            # ni se pierden al soltarlos ni se anota lo que no se vio abrir


def test_huevos_de_antes(tmp_path):
    db = Base(str(tmp_path))
    k = lambda uid, **x: mon(uid, nivel_captura=0, **x)
    with db.tx() as c:
        c.execute("INSERT INTO usuarios(id,nombre,clave,admin,creado) VALUES(1,'a','',1,0),(2,'b','',0,0)")
        c.execute("INSERT INTO lockes(id,nombre,creado) VALUES(1,'x',0)")
        for u, equipo, caja in (1, [mon(), k("000000c1")], []), (2, [k("000000c2", huevo=True)], [k("000000c3"), k("000000c4")]):
            c.execute("INSERT INTO jugadores(locke,usuario,estado,cajas) VALUES(1,?,?,?)", (u, json.dumps(dict(equipo=equipo)), json.dumps([dict(nombre="C", mons=caja)])))
        c.execute("INSERT INTO intercambios(locke,de,a,doy,pido,estado,creado,momento) VALUES(1,1,2,?,?,'hecho',5,5)", (json.dumps(k("000000c4")), json.dumps(k("000000c1"))))
        c.execute("DROP TABLE huevos")
    db.con.close()
    db = Base(str(tmp_path))
    assert sorted(tuple(f.values()) for f in db.todo("SELECT uid,usuario FROM huevos")) == [("000000c1", 2), ("000000c3", 2), ("000000c4", 1)]
    db.borrar_lockes([1])
    assert not db.todo("SELECT 1 FROM huevos")

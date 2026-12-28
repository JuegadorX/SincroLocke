import copy, hashlib, sqlite3, time

import pytest
from starlette.testclient import TestClient

from servidor.app import crear_app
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
    inv = M.jefe.post("/api/invitaciones", json={}).json()["invitacion"]
    M.inv = inv
    assert M.ana.post("/api/registro", json=dict(invitacion=inv, usuario="ana", clave=CLAVE)).status_code == 200
    M.id = M.jefe.post("/api/lockes", json=dict(nombre="Prueba", desde_bolas=True)).json()["id"]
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
    assert m.ana.post("/api/invitaciones", json={}).status_code == 403
    assert m.ana.post("/api/lockes", json=dict(nombre="x", desde_bolas=True)).status_code == 403
    assert m.ana.put(f"/api/lockes/{m.id}/parche", content=b"SLKP1\nx").status_code == 403
    assert m.ana.post(f"/api/lockes/{m.id}/anular", json=dict(tipo="muerte", id=1, motivo="porque sí")).status_code == 403


def test_token_del_lanzador_no_abre_la_web_ni_al_reves(m):
    t = m.lanz.headers["Authorization"][7:]
    assert m.nuevo(cookies={"__Host-sincrolocke": t}).get("/api/yo").status_code == 401
    c = m.ana.cookies["__Host-sincrolocke"]
    assert m.nuevo().post(f"/api/cliente/lockes/{m.id}/datos", json=envio(), headers={"Authorization": "Bearer " + c}).status_code == 401


def test_invitacion_de_un_solo_uso(m):
    d = dict(invitacion=m.inv, usuario="otro", clave=CLAVE)
    assert m.nuevo().post("/api/registro", json=d).status_code == 403
    assert m.nuevo().post("/api/registro", json=dict(d, invitacion="nada")).status_code == 403


def test_registro_valida(m):
    inv = m.jefe.post("/api/invitaciones", json={}).json()["invitacion"]
    p = lambda **k: m.nuevo().post("/api/registro", json=dict(dict(invitacion=inv, usuario="luis", clave=CLAVE), **k)).status_code
    assert [p(clave="corta"), p(usuario="<b>"), p(usuario="ANA"), p(admin=True), p()] == [400, 400, 409, 400, 200]


def test_texto_imposible_de_codificar(m):
    malo = {"content-type": "application/json"}
    for ruta, d in (("/api/entrar", '{"usuario":"\\ud800","clave":"x"}'), ("/api/entrar", '{"usuario":"ana","clave":"\\ud800"}'),
                    ("/api/registro", '{"invitacion":"\\ud800","usuario":"eva","clave":"una-clave-de-prueba"}')):
        assert m.nuevo().post(ruta, content=d, headers=malo).status_code == 400


def test_cookie_segura_y_secretos_no_guardados(m):
    r = m.nuevo().post("/api/entrar", json=dict(usuario="ana", clave=CLAVE))
    c = r.headers["set-cookie"].lower()
    assert all(x in c for x in ("__host-", "httponly", "secure", "samesite=strict"))
    crudo = b"".join(p.read_bytes() for p in m.dir.glob("sincrolocke.db*"))
    assert CLAVE.encode() not in crudo and r.cookies["__Host-sincrolocke"].encode() not in crudo and m.inv.encode() not in crudo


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
    m.manda(envio(9000, seguido=False))       # ha jugado sin el lanzador
    m.manda(envio(9001, entrenador=8))
    assert m.tipos() == ["empieza", "reinicio", "aviso_atras", "aviso_atras", "aviso_hueco", "aviso_otra_partida"]


def test_vuelta_atras_vista_por_el_lanzador(m):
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
    assert m.ver()["jugadores"] == []


def test_cajas_y_tamano(m):
    c = [dict(nombre="CAJA 1", mons=[{k: v for k, v in mon("000000%02x" % i).items() if k not in ("ps", "ps_max", "estado")} for i in range(30)])] * 18
    assert m.manda(dict(envio(), cajas=c)).status_code == 200
    ana = m.ver()["jugadores"][0]
    assert ana["conectado"] and len(m.ana.get(f"/api/lockes/{m.id}/cajas/{ana['id']}").json()) == 18
    r = m.lanz.post(f"/api/cliente/lockes/{m.id}/datos", content=b" " * (3 * 2**20), headers={"Content-Type": "application/json"})
    assert r.status_code == 413

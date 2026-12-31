"""Intercambios y cambio de ROM. Las partidas guardadas son inventadas: mismo formato que las del juego, sin nada suyo dentro."""
import binascii, hashlib, io, json, struct, time

import pytest

from lector import ORDEN
from servidor import cambio
from tests.test_servidor import CLAVE, envio, m, mon      # noqa: F401 (m es la preparación común)


def crudo(uid, especie, marcas=0):
    """Los 136 bytes de un Pokémon del PC, cifrados como en el juego."""
    pid, trozos, b = int(uid, 16), [struct.pack("<HHII", especie, 0, 7, 135) + bytes(20), bytes(32), bytes(32), bytes(32)], bytearray(128)
    for k, i in enumerate(ORDEN[(pid >> 13 & 31) % 24]):
        b[i * 32:i * 32 + 32] = trozos[k]
    s = suma = sum(struct.unpack("<64H", b)) & 0xFFFF
    r = []
    for w in struct.unpack("<64H", b):
        s = (s * 0x41C64E6D + 0x6073) & 0xFFFFFFFF
        r.append(w ^ s >> 16)
    return struct.pack("<IHH64H", pid, marcas, suma, *r)


def bloque(d, inicio, cual, cuenta):
    o, n = cual
    struct.pack_into("<IIIH", d, inicio + o + n - 16, cuenta, n, cambio.MARCA, int(cual is cambio.CAJAS))
    struct.pack_into("<H", d, inicio + o + n - 2, binascii.crc_hqx(bytes(d[inicio + o:inicio + o + n - 16]), 0xFFFF))


def sav(mons, tiempo=100, entrenador=7, cuentas=(4, 5)):
    """`mons`: {(caja, hueco): crudo} de la copia buena; la otra copia es anterior y está vacía."""
    d = bytearray(b"\xff" * cambio.TAM)
    for i, (inicio, cuenta) in enumerate(zip(cambio.COPIAS, cuentas)):
        d[inicio:inicio + cambio.GENERAL[1]] = bytes(cambio.GENERAL[1])
        d[inicio + cambio.CAJAS[0]:inicio + sum(cambio.CAJAS)] = bytes(cambio.CAJAS[1])
        struct.pack_into("<I", d, inicio + 0x74, entrenador)
        struct.pack_into("<HBB", d, inicio + 0x86, tiempo // 3600, tiempo // 60 % 60, tiempo % 60)
        if cuenta == max(cuentas):
            for (c, h), x in mons.items():
                p = inicio + cambio.CAJAS[0] + c * 0x1000 + h * cambio.POKEMON
                d[p:p + cambio.POKEMON] = x
        for cual in (cambio.GENERAL, cambio.CAJAS):
            bloque(d, inicio, cual, cuenta)
    return bytes(d)


# --- la partida guardada ---

@pytest.mark.parametrize("cuentas", [(4, 5), (6, 5)])
def test_cambia_solo_ese_hueco(cuentas):
    a = cambio.COPIAS[cuentas[0] < cuentas[1]] + cambio.CAJAS[0]
    for n in range(24):                                     # todas las formas de barajar
        uid = f"{n << 13 | 5:08x}"
        d = sav({(2, 7): crudo(uid, 93), (0, 0): crudo("000000ff", 16)}, cuentas=cuentas)
        assert cambio.leer(d) == (7, 100) and (p := cambio.buscar(d, uid, 93)) == a + 0x2000 + 7 * 0x88
        assert cambio.buscar(d, uid, 94) is None and cambio.buscar(d, "00000abc", 93) is None
    nuevo = cambio.sustituir(d, p, crudo("0000beef", 25))
    assert cambio.leer(nuevo) == (7, 100) and cambio.buscar(nuevo, "0000beef", 25) == p and cambio.buscar(nuevo, uid, 93) is None
    assert cambio.buscar(nuevo, "000000ff", 16) == a
    cambian = {i for i in range(len(d)) if d[i] != nuevo[i]}
    suma = a + cambio.CAJAS[1] - 2
    assert cambian <= {*range(p, p + 0x88), *range(a + 0x12004, a + 0x12008), suma, suma + 1}
    assert struct.unpack_from("<I", nuevo, a + 0x12004)[0] == (1 << 18) - 1       # si no, el siguiente guardado del juego lo perdería


def test_no_toca_partidas_dudosas():
    bien = sav({(0, 0): crudo("0000000a", 16)})
    general = bytearray(bien)
    general[0x40000 + 0x90] ^= 1                            # la copia nueva, dañada: el juego cargaría la antigua, pero las cajas nuevas son posteriores
    medias = bytearray(bien)
    bloque(medias, 0, cambio.GENERAL, 6)                    # apagado a medio guardar
    for d in (b"", bytes(cambio.TAM), b"\xff" * cambio.TAM, bytes(general), bytes(medias)):
        with pytest.raises(cambio.NoVale):
            cambio.leer(d)
    x = bytearray(crudo("0000000a", 16))
    x[40] ^= 1
    for malos in ({(0, 0): bytes(x)}, {(0, 0): crudo("0000000a", 16, marcas=4)}, {(0, 0): crudo("0000000a", 16), (3, 3): crudo("0000000a", 16)}):
        with pytest.raises(cambio.NoVale):
            cambio.buscar(sav(malos), "0000000a", 16)


# --- el trato entero ---

A, B = "0000000a", "0000000b"
ficha = lambda uid, especie, mote: mon(uid, especie=especie, mote=mote)


@pytest.fixture
def t(m):       # noqa: F811
    """Ana y Eva, cada una con uno en el PC y la partida guardada en el servidor."""
    web = m.nuevo()
    m.eva_id = web.post("/api/registro", json=dict(usuario="eva", clave=CLAVE)).json()["id"]
    m.mete(m.eva_id)
    app = m.nuevo()
    app.headers["Authorization"] = "Bearer " + app.post("/api/cliente/entrar", json=dict(usuario="eva", clave=CLAVE)).json()["token"]
    m.eva, m.P, m.T = app, f"/api/cliente/lockes/{m.id}/partida", f"/api/lockes/{m.id}/intercambio"
    m.turno = {}

    def juega(quien, uid, especie, mote, tiempo=100, d=None, extra=()):
        x = m.turno[quien] = quien.post(m.P, json={}).json()["turno"]
        cajas = [dict(nombre="CAJA 1", mons=[ficha(uid, especie, mote)])]
        assert quien.post(f"/api/cliente/lockes/{m.id}/datos", json=dict(envio(tiempo=tiempo), cajas=cajas)).status_code == 200
        assert quien.put(m.P + "/sav", content=d or sav({(1, 2): crudo(uid, especie)}, tiempo), headers={"X-Turno": x, "X-Tiempo": str(tiempo)}).status_code == 200
        for tipo in extra:
            assert quien.put(f"{m.P}/{tipo}", content=b"autoguardado", headers={"X-Turno": x, "X-Tiempo": str(tiempo)}).status_code == 200

    def cierran():
        with m.db.tx() as c:
            c.execute("UPDATE jugadores SET visto=visto-60")
    m.juega, m.cierran = juega, cierran
    m.permite = lambda si=True: m.jefe.post(f"/api/lockes/{m.id}/intercambios", json=dict(intercambios=si)).status_code
    m.propone = lambda **k: m.ana.post(m.T, json=dict(dict(con=m.eva_id, doy=A, pido=B), **k))
    m.hace = lambda quien, que, n=1: quien.post(f"{m.T}/{n}", json=dict(que=que))
    juega(m.lanz, A, 93, "FANTASMA", extra=["web"])
    juega(m.eva, B, 25, "CHISPA", extra=["web"])
    return m


def test_intercambio_entero(t):
    assert t.propone().status_code == 409 and t.ana.post(f"/api/lockes/{t.id}/intercambios", json=dict(intercambios=True)).status_code == 403
    assert t.permite() == 200 and t.propone().status_code == 200
    x = t.ver()["intercambios"][0]
    assert (x["de"], x["a"], x["doy"]["mote"], x["pido"]["especie"], x["estado"]) == (t.ana_id, t.eva_id, "FANTASMA", 25, "propuesto")
    assert t.hace(t.ana, "aceptar").status_code == 409 and t.hace(t.ana, "cambiar").status_code == 409      # no puede aceptarse a sí misma
    t.jefe.post(f"/api/lockes/{t.id}/miembros", json=dict(usuario=1, dentro=True))
    assert t.hace(t.jefe, "aceptar").status_code == 404                                                     # ni aceptarlo un tercero
    f = t.hace(t.eva, "aceptar").json()["faltan"]                                                           # desde la app también se puede
    assert len(f) == 2 and all("juego abierto" in y for y in f) and t.ver()["intercambios"][0]["estado"] == "aceptado"
    t.cierran()
    antes = {q: q.post(t.P, json={}).json() for q in (t.lanz, t.eva)}
    assert t.hace(t.ana, "cambiar").json() == dict(faltan=[])
    for q, sale, entra in ((t.lanz, (A, 93), (B, 25)), (t.eva, (B, 25), (A, 93))):
        d = q.get(t.P + "/sav").content
        assert cambio.leer(d) == (7, 100) and cambio.buscar(d, *entra) and cambio.buscar(d, *sale) is None
        assert q.get(t.P + "/web").status_code == 404                # nadie sigue desde un autoguardado de antes
        assert q.put(t.P + "/sav", content=sav({}), headers={"X-Turno": antes[q]["turno"]}).status_code == 409      # ni pisa la nueva
        assert q.post(t.P, json={}).json()["partidas"] != antes[q]["partidas"]
    v = t.ver()
    assert v["intercambios"][0]["estado"] == "hecho" and [h["tipo"] for h in v["historial"]].count("intercambio") == 1
    assert [t.ana.get(f"/api/lockes/{t.id}/cajas/{u}").json()[0]["mons"][0]["mote"] for u in (t.ana_id, t.eva_id)] == ["CHISPA", "FANTASMA"]
    assert t.hace(t.eva, "cambiar").status_code == t.hace(t.eva, "cancelar").status_code == 409              # una sola vez
    assert t.db.uno("SELECT count(*) n FROM copias")["n"] == 4                                              # lo de antes sigue guardado


def test_no_se_hace_si_algo_no_cuadra(t):
    t.permite()
    t.propone()
    t.hace(t.eva, "aceptar")
    fichero = lambda: sorted(p.name for p in (t.dir / "partidas").iterdir())

    def falta(texto):
        t.cierran()
        antes, r = fichero(), t.hace(t.ana, "cambiar").json()["faltan"]
        assert len(r) == 1 and texto in r[0], r
        assert fichero() == antes and t.ver()["intercambios"][0]["estado"] == "aceptado"
    t.juega(t.lanz, A, 93, "FANTASMA", 900, sav({(1, 2): crudo(A, 93)}, 200))
    falta("ana: ha jugado después de guardar")
    t.juega(t.lanz, A, 93, "FANTASMA", 1000, sav({}, 1000))
    falta("ana: FANTASMA no está en el PC")
    t.juega(t.lanz, A, 93, "FANTASMA", 1100, sav({(1, 2): crudo(A, 93)}, 1100, entrenador=8))
    falta("otro entrenador")
    t.juega(t.lanz, A, 93, "FANTASMA", 1200, bytes(cambio.TAM))
    falta("dañada")
    t.juega(t.lanz, A, 93, "FANTASMA", 1300)
    t.mete(t.eva_id, False)
    falta("eva ya no está")
    t.mete(t.eva_id)
    t.permite(False)
    assert t.hace(t.ana, "cambiar").status_code == 409
    t.permite()
    assert t.eva.post(f"/api/cliente/lockes/{t.id}/datos", json=envio(tiempo=130, sucesos=[dict(tipo="muerte", mapa=33, mon=ficha(B, 25, "CHISPA"), rival=16)])).status_code == 200
    falta("ha muerto")
    assert t.hace(t.eva, "cancelar").status_code == 200 and t.ver()["intercambios"] == []


def test_propuestas_malas(t):
    t.permite()
    for k in (dict(con=t.ana_id), dict(con=99), dict(doy=B), dict(pido=A), dict(pido="0000ffff")):
        assert t.propone(**k).status_code == 409, k
    for k in (dict(con=0), dict(doy="x"), dict(doy="../a"), dict(mas=1)):
        assert t.propone(**k).status_code == 400, k
    assert t.hace(t.ana, "otra").status_code == 400 and t.hace(t.ana, "aceptar", 9).status_code == 404
    assert t.nuevo().post(t.T, json=dict(con=1, doy=A, pido=B)).status_code == 401
    assert [t.propone().status_code for _ in range(11)] == [200] * 10 + [409]


def test_quien_vuelve_a_tener_el_que_dio_queda_avisado(t):
    t.permite()
    t.propone()
    t.cierran()
    assert t.hace(t.eva, "aceptar").json() == dict(faltan=[])           # si todo está listo, se hace al aceptar
    avisos = lambda: [h["usuario"] for h in t.ver()["historial"] if h["tipo"] == "aviso_clon"]
    t.juega(t.eva, A, 93, "FANTASMA", 110)
    assert avisos() == []
    t.juega(t.lanz, A, 93, "FANTASMA", 110)
    t.juega(t.lanz, A, 93, "FANTASMA", 120)
    assert avisos() == [t.ana_id]                                       # una vez, y solo quien lo dio
    # Si se lo devuelven en otro intercambio, ya no hay nada raro
    t.juega(t.lanz, B, 25, "CHISPA", 130)
    t.propone(doy=B, pido=A)
    t.cierran()
    assert t.hace(t.eva, "aceptar", 2).json() == dict(faltan=[])
    t.juega(t.lanz, A, 93, "FANTASMA", 140)
    assert avisos() == [t.ana_id]


# --- mensajes nuevos ---

def test_cuenta_los_mensajes_nuevos_de_los_demas(t):
    D, C = f"/api/cliente/lockes/{t.id}/datos?leido=", f"/api/lockes/{t.id}/chat"
    dice = lambda q, n: q.post(C, json=dict(texto=n)).status_code == 200
    assert dice(t.eva, "uno") and dice(t.ana, "mío") and dice(t.eva, "dos")
    r = lambda leido, tiempo: t.lanz.post(D + leido, json=envio(tiempo=tiempo)).json()
    solo = lambda x: {k: x[k] for k in ("ultimo", "nuevos") if k in x}
    assert solo(r("0", 101)) == dict(ultimo=3, nuevos=2) and r("1", 102)["nuevos"] == 1 and r("3", 103)["nuevos"] == 0
    assert [solo(r(x, 104)) for x in ("", "-1", "x", "9" * 30, "²")] == [{}] * 5 and "nuevos" not in t.manda(envio(tiempo=105)).json()


def test_menciones(t):
    from servidor.app import menciona
    assert all(menciona(x, "Ana") for x in ("@ana hola", "eh, @ANA!", "(@Ana)", "@ana- ven", "@everyone", "ojo @all", "@todos"))
    assert not any(menciona(x, "Ana") for x in ("ana", "@anabel", "@ana-2", "a@ana.es", "@@ana", "@ ana", "@al"))
    D, C = f"/api/cliente/lockes/{t.id}/datos?leido=", f"/api/lockes/{t.id}/chat"
    for quien, x in ((t.eva, "@ana ven"), (t.eva, "nada"), (t.eva, "@eva yo"), (t.ana, "@all mío"), (t.eva, "@everyone <b>ya</b>")):
        assert quien.post(C, json=dict(texto=x)).status_code == 200
    r = lambda leido, tiempo: [(x["id"], x["nombre"], x["texto"]) for x in t.lanz.post(D + leido, json=envio(tiempo=tiempo)).json()["menciones"]]
    assert r("0", 101) == [(1, "eva", "@ana ven"), (5, "eva", "@everyone <b>ya</b>")] and r("1", 102) == [(5, "eva", "@everyone <b>ya</b>")] and r("5", 103) == []


# --- otra ROM compatible ---

def test_cambiar_roms(m, monkeypatch, capsys):       # noqa: F811
    from servidor import gestion
    sha = lambda b: hashlib.sha256(b).hexdigest()
    for n in range(2):
        assert m.jefe.post(f"/api/lockes/{m.id}/roms", content=b"SLKP1\n" + bytes([n]), headers={"X-Base": "a" * 64, "X-Final": f"{n:064x}", "X-Tam": "5"}).status_code in (200, 201)
    antes, parches = m.lanz.get("/api/lockes").json()[0], [b"SLKP1\nnuevo" + bytes([n]) for n in range(2)]
    vieja = int(antes["final_sha"], 16)
    monkeypatch.setenv("SINCROLOCKE_DATOS", str(m.dir))
    ficheros = lambda: sorted(p.name for p in (m.dir / "parches").iterdir())

    def cambia(roms=(0, 1), datos=None, locke=m.id, base="a" * 64):
        cab = [dict(antes=f"{n:064x}", base_sha=base, final_sha=f"{n + 16:064x}", final_tam=6, parche_sha=sha(parches[n]), tam=len(parches[n])) for n in roms]
        f = io.BytesIO(datos if datos is not None else json.dumps(cab).encode() + b"\n" + b"".join(parches[n] for n in roms))
        monkeypatch.setattr("sys.argv", ["gestion", "cambiar-roms", str(locke)])
        monkeypatch.setattr("sys.stdin", io.TextIOWrapper(f))
        try:
            gestion.main()
        except SystemExit as e:
            return e.code
    previos = ficheros()
    for k in (dict(roms=(0,)), dict(datos=b""), dict(datos=b"[1]\n"), dict(datos=b"\xff\n"), dict(locke=99), dict(locke="x"), dict(base="b" * 64)):
        assert cambia(**k), k
    bueno = json.dumps([dict(antes="0" * 64, base_sha="a" * 64, final_sha="f" * 64, final_tam=6, parche_sha=sha(b"otra"), tam=9)]).encode() + b"\n" + parches[0]
    assert "dañado" in cambia(datos=bueno) and ficheros() == previos and m.lanz.get("/api/lockes").json()[0] == antes
    assert cambia() is None and "2 ROM cambiadas" in capsys.readouterr().out
    l = m.lanz.get("/api/lockes").json()[0]
    assert l["final_sha"] == f"{vieja + 16:064x}" and l["antes"] == antes["final_sha"] and l["base_sha"] == antes["base_sha"]
    assert m.lanz.get(f"/api/lockes/{m.id}/parche").content == parches[vieja] and set(previos) < set(ficheros())
    assert "ya estaba" in cambia() and len(ficheros()) == 4
    m.db.borrar_lockes([m.id])
    assert ficheros() == []

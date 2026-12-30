"""Intercambios del locke: proponer, aceptar y cambiar los dos Pokémon en las partidas guardadas en el servidor."""
import json, os, secrets, time

from . import cambio
from .reglas import anotar

MAX_ABIERTOS, SIN_GUARDAR, CERRADO = 10, 60, 30          # segundos jugados sin guardar que se perdonan, y sin señales para dar el juego por cerrado
FICHA = ("uid", "especie", "mote", "nivel", "shiny")


def _uno(c, sql, *a):
    f = c.execute(sql, a).fetchone()
    return dict(f) if f else None


def _nombre(c, u):
    return c.execute("SELECT nombre FROM usuarios WHERE id=?", (u,)).fetchone()["nombre"]


def _muerto(c, L, u, uid):
    return c.execute("SELECT 1 FROM muertes WHERE locke=? AND usuario=? AND uid=? AND anulado=0", (L, u, uid)).fetchone()


def _busca(c, L, u, uid):
    j = _uno(c, "SELECT estado,cajas FROM jugadores WHERE locke=? AND usuario=?", L, u) or {}
    todos = json.loads(j.get("estado") or "{}").get("equipo", []) + [m for x in json.loads(j.get("cajas") or "[]") for m in x["mons"]]
    return next((m for m in todos if m["uid"] == uid), None)


def proponer(c, L, de, a, doy, pido):
    """Apunta la propuesta. Devuelve por qué no puede ser, o None."""
    if de == a or not all(c.execute("SELECT 1 FROM miembros WHERE locke=? AND usuario=?", (L, u)).fetchone() for u in (de, a)):
        return "Ese jugador no está en el locke."
    if c.execute("SELECT count(*) n FROM intercambios WHERE locke=? AND de=? AND estado IN ('propuesto','aceptado')", (L, de)).fetchone()["n"] >= MAX_ABIERTOS:
        return "Tienes demasiadas propuestas abiertas. Cancela alguna."
    fichas = []
    for u, uid in ((de, doy), (a, pido)):
        m = _busca(c, L, u, uid)
        if not m or m["huevo"]:
            return f"{_nombre(c, u)} ya no tiene ese Pokémon." if not m else "Los huevos no se pueden cambiar."
        if _muerto(c, L, u, uid):
            return f"{m['mote']} está muerto."
        fichas.append(json.dumps({k: m[k] for k in FICHA}, ensure_ascii=False))
    ahora = int(time.time())
    c.execute("INSERT INTO intercambios(locke,de,a,doy,pido,estado,creado,momento) VALUES(?,?,?,?,?,'propuesto',?,?)", (L, de, a, *fichas, ahora, ahora))


def _lado(c, carpeta, L, u, m):
    """Lo que hace falta de uno de los dos. Lanza NoVale con el motivo si aún no se puede."""
    n, ahora = _nombre(c, u), int(time.time())
    j = _uno(c, "SELECT * FROM jugadores WHERE locke=? AND usuario=?", L, u)
    p = {f["tipo"]: dict(f) for f in c.execute("SELECT * FROM partidas WHERE locke=? AND usuario=?", (L, u))}
    if not c.execute("SELECT 1 FROM miembros WHERE locke=? AND usuario=?", (L, u)).fetchone():
        raise cambio.NoVale(f"{n} ya no está en el locke.")
    if _muerto(c, L, u, m["uid"]):
        raise cambio.NoVale(f"{m['mote']} ha muerto: cancelad el intercambio.")
    if j and j["visto"] and ahora - j["visto"] < CERRADO:
        raise cambio.NoVale(f"{n} tiene el juego abierto. Tiene que guardar, salir y esperar medio minuto.")
    if not j or "sav" not in p:
        raise cambio.NoVale(f"{n} todavía no tiene ninguna partida guardada en el servidor.")
    with open(os.path.join(carpeta, "partidas", p["sav"]["fichero"]), "rb") as f:
        d = f.read()
    try:
        entrenador, tiempo = cambio.leer(d)
        if j["entrenador"] != entrenador:
            raise cambio.NoVale("la partida guardada es de otro entrenador")
        jugado = max([j["tiempo"] or 0] + [x["tiempo"] or 0 for x in p.values() if x["version"] > p["sav"]["version"]])
        if jugado - tiempo > SIN_GUARDAR:
            raise cambio.NoVale("ha jugado después de guardar. Tiene que guardar desde el menú del juego y salir")
        sitio = cambio.buscar(d, m["uid"], m["especie"])
        if sitio is None:
            raise cambio.NoVale(f"{m['mote']} no está en el PC. Tiene que dejarlo en una caja, guardar desde el menú del juego y salir")
    except cambio.NoVale as e:
        raise cambio.NoVale(f"{n}: {e}.")
    return dict(usuario=u, sav=p["sav"], tiempo=tiempo, d=d, sitio=sitio, cajas=json.loads(j["cajas"] or "[]"), m=m)


def hacer(c, carpeta, x, creados):
    """Cambia los dos a la vez, o ninguno. `creados` recibe las rutas nuevas, para borrarlas si algo falla. Devuelve (motivos, anotado)."""
    L, lados, motivos, nuevo = x["locke"], [], [], []
    for u, m in ((x["de"], json.loads(x["doy"])), (x["a"], json.loads(x["pido"]))):
        try:
            lados.append(_lado(c, carpeta, L, u, m))
        except cambio.NoVale as e:
            motivos.append(str(e))
    if motivos:
        return motivos, []
    A, B = lados
    fichas = [next((k for y in s["cajas"] for k in y["mons"] if k["uid"] == s["m"]["uid"]), None) for s in lados]
    partidas, ahora = cambio.cambiar(A["d"], A["sitio"], B["d"], B["sitio"]), int(time.time())
    for s, d, suya, otra in zip(lados, partidas, fichas, fichas[::-1]):
        nombre, u = secrets.token_hex(16), s["usuario"]
        ruta = os.path.join(carpeta, "partidas", nombre)
        creados.append(ruta)
        with open(ruta, "xb") as f:
            f.write(d)
            f.flush()
            os.fsync(f.fileno())
        # Turno nuevo: si alguien la tuviera abierta en segundo plano, ya no podría escribir encima
        n = c.execute("INSERT INTO turnos(locke,usuario,turno,version) VALUES(?,?,?,1) ON CONFLICT(locke,usuario) DO UPDATE SET turno=excluded.turno,version=version+1 RETURNING version",
                      (L, u, secrets.token_hex(16))).fetchone()["version"]
        # Los autoguardados son de antes del cambio: se quitan para que nadie siga desde ellos
        for f in c.execute("SELECT fichero FROM partidas WHERE locke=? AND usuario=? AND tipo<>'sav'", (L, u)).fetchall():
            c.execute("INSERT INTO copias VALUES(?,?,?)", (x["id"], u, f["fichero"]))
        c.execute("INSERT INTO copias VALUES(?,?,?)", (x["id"], u, s["sav"]["fichero"]))
        c.execute("DELETE FROM partidas WHERE locke=? AND usuario=?", (L, u))
        c.execute("INSERT INTO partidas VALUES(?,?,'sav',?,?,?,?,?)", (L, u, nombre, len(d), n, s["tiempo"], ahora))
        if suya and otra:
            for y in s["cajas"]:
                y["mons"] = [otra if k["uid"] == suya["uid"] else k for k in y["mons"]]
        c.execute("UPDATE jugadores SET tiempo=?,cajas=? WHERE locke=? AND usuario=?", (s["tiempo"], json.dumps(s["cajas"], ensure_ascii=False), L, u))
    c.execute("UPDATE intercambios SET estado='hecho',momento=? WHERE id=?", (ahora, x["id"]))
    anotar(c, L, x["de"], "intercambio", dict(con=x["a"], da=A["m"], recibe=B["m"]), nuevo)
    return [], nuevo

"""Torneos de Showdown del locke: la inscripción con el equipo cerrado, el cuadro por SOT, los pases directos y los resultados que mandan los propios jugadores."""
import json, time

from .reglas import anotar

MINIMO, MAXIMO = 2, 64
PLAZO = 60, 90 * 86400                         # lo antes y lo más tarde que se puede cerrar la inscripción


def orden(n):
    """Puestos de arriba abajo del cuadro, para que los mejores se crucen lo más tarde posible: 1-4 y 2-3; 1-8, 4-5, 2-7 y 3-6…"""
    l = [1]
    while len(l) < n:
        l = [x for s in l for x in (s, 2 * len(l) + 1 - s)]
    return l


def _pasa(c, t, ronda, hueco, gana):
    """Cierra un combate y lleva al que gana a la ronda siguiente. Devuelve si era la final."""
    c.execute("UPDATE combates SET ganador=? WHERE torneo=? AND ronda=? AND hueco=?", (gana, t, ronda, hueco))
    lado = "b" if hueco % 2 else "a"
    return not c.execute(f"UPDATE combates SET {lado}=? WHERE torneo=? AND ronda=? AND hueco=?", (gana, t, ronda + 1, hueco // 2)).rowcount


def plazo(cierra):
    """Por qué no vale esa fecha límite, o None."""
    falta = cierra - time.time()
    return "La fecha límite tiene que ser dentro de un minuto como poco." if falta < PLAZO[0] else "La fecha límite no puede pasar de 90 días." if falta > PLAZO[1] else None


def abrir(c, L, por, cierra, nuevos):
    ahora = int(time.time())
    c.execute("INSERT INTO torneos(locke,por,creado,momento,estado,cierra) VALUES(?,?,?,?,'abierto',?)", (L, por, ahora, ahora, cierra))
    anotar(c, L, por, "torneo_abre", dict(cierra=cierra), nuevos)


def inscripcion(c, t):
    """¿Sigue abierta la inscripción? Se cierra al hacer el cuadro."""
    return not c.execute("SELECT 1 FROM combates WHERE torneo=?", (t,)).fetchone()


def apuntar(c, x, j, nuevos):
    """Guarda el equipo vivo que tiene ahora: es con el que jugará, siga como siga su partida. Apuntarse otra vez lo cambia. Devuelve por qué no puede ser, o None."""
    if not j or not j["vivos"]:
        return "No tienes ningún Pokémon vivo en el equipo."
    ya = c.execute("SELECT equipo FROM inscritos WHERE torneo=? AND usuario=?", (x["id"], j["id"])).fetchone()
    if not ya and c.execute("SELECT count(*) FROM inscritos WHERE torneo=?", (x["id"],)).fetchone()[0] >= MAXIMO:
        return f"No caben más de {MAXIMO} jugadores."
    equipo = json.dumps(j["vivos"], ensure_ascii=False)
    if ya and ya["equipo"] == equipo:
        return None
    c.execute("INSERT INTO inscritos VALUES(?,?,0,?,?) ON CONFLICT DO UPDATE SET sot=excluded.sot,equipo=excluded.equipo", (x["id"], j["id"], j["sot"], equipo))
    anotar(c, x["locke"], j["id"], "torneo_apunta", dict(cuantos=len(j["vivos"]), otra=bool(ya)), nuevos)
    return None


def borrarse(c, x, u, nuevos):
    if c.execute("DELETE FROM inscritos WHERE torneo=? AND usuario=?", (x["id"], u)).rowcount:
        anotar(c, x["locke"], u, "torneo_sale", {}, nuevos)


def vencer(c, L, nuevos):
    """Cierra la inscripción que haya llegado a su hora. Con menos de dos apuntados, el torneo se cancela."""
    x = c.execute("SELECT * FROM torneos WHERE locke=? AND estado='abierto' AND cierra<=?", (L, int(time.time()))).fetchone()
    if x and inscripcion(c, x["id"]) and not cerrar(c, x, nuevos):
        cancelar(c, x, x["por"], nuevos, pocos=True)


def cancelar(c, x, por, nuevos, **datos):
    c.execute("UPDATE torneos SET estado='cancelado',momento=? WHERE id=?", (int(time.time()), x["id"]))
    anotar(c, x["locke"], por, "torneo_cancelado", datos, nuevos)


def cerrar(c, x, nuevos):
    """Hace el cuadro con los apuntados que sigan en el locke, de más a menos fuerte. Devuelve si había bastantes."""
    t, L = x["id"], x["locke"]
    van = [f["usuario"] for f in c.execute("SELECT i.usuario FROM inscritos i JOIN usuarios u ON u.id=i.usuario JOIN miembros m ON m.usuario=i.usuario AND m.locke=? WHERE i.torneo=? ORDER BY i.sot DESC,u.nombre", (L, t))]
    if len(van) < MINIMO:
        return False
    c.execute(f"DELETE FROM inscritos WHERE torneo=? AND usuario NOT IN ({','.join('?' * len(van))})", (t, *van))
    c.executemany("UPDATE inscritos SET puesto=? WHERE torneo=? AND usuario=?", [(i, t, u) for i, u in enumerate(van, 1)])
    total = 1
    while total < len(van):
        total *= 2
    puesto = dict(enumerate(van, 1))
    en = [puesto.get(x) for x in orden(total)]
    ronda, n = 1, total // 2
    while n:
        for i in range(n):
            c.execute("INSERT INTO combates(torneo,ronda,hueco,a,b) VALUES(?,?,?,?,?)", (t, ronda, i, *(en[2 * i:2 * i + 2] if ronda == 1 else (None, None))))
        ronda, n = ronda + 1, n // 2
    for i in range(total // 2):                # sin rival: pasa directo. Con este orden siempre son los primeros
        if en[2 * i + 1] is None:
            _pasa(c, t, 1, i, en[2 * i])
    anotar(c, L, x["por"], "torneo", dict(jugadores=len(van)), nuevos)
    return True


def resultado(c, x, u, ronda, hueco, gana, decide, nuevos):
    """Apunta lo que dice un jugador, o lo que decide el administrador. Si los dos dicen lo mismo, se avanza. Devuelve por qué no puede ser, o None."""
    k = c.execute("SELECT * FROM combates WHERE torneo=? AND ronda=? AND hueco=?", (x["id"], ronda, hueco)).fetchone()
    if not k or k["a"] is None or k["b"] is None:
        return "Ese combate todavía no tiene a los dos jugadores."
    if k["ganador"] is not None:
        return "Ese combate ya está decidido."
    if gana not in (k["a"], k["b"]):
        return "Ese jugador no está en el combate."
    if decide:
        c.execute("UPDATE combates SET decidido=1 WHERE torneo=? AND ronda=? AND hueco=?", (x["id"], ronda, hueco))
    elif u not in (k["a"], k["b"]):
        return "Ese combate no es tuyo."
    else:
        mio, suyo = ("dice_a", "dice_b") if u == k["a"] else ("dice_b", "dice_a")
        c.execute(f"UPDATE combates SET {mio}=? WHERE torneo=? AND ronda=? AND hueco=?", (gana, x["id"], ronda, hueco))
        if k[suyo] != gana:
            return None
    if _pasa(c, x["id"], ronda, hueco, gana):
        c.execute("UPDATE torneos SET estado='acabado',ganador=?,momento=? WHERE id=?", (gana, int(time.time()), x["id"]))
        n = c.execute("SELECT count(*) n FROM inscritos WHERE torneo=?", (x["id"],)).fetchone()["n"]
        anotar(c, x["locke"], gana, "torneo_gana", dict(jugadores=n, contra=k["b"] if gana == k["a"] else k["a"]), nuevos)
    return None


def lista(db, L, yo):
    """Los torneos del locke, el último primero. El equipo de cada uno solo va en el que se está jugando; durante la inscripción, cada uno ve solo el suyo."""
    r = db.todo("SELECT id,creado,momento,estado,ganador,cierra FROM torneos WHERE locke=? AND estado<>'cancelado' ORDER BY id DESC LIMIT 40", L)
    for t in r:
        t["jugadores"] = db.todo("SELECT i.usuario id,u.nombre,i.puesto,i.sot,i.equipo FROM inscritos i JOIN usuarios u ON u.id=i.usuario WHERE i.torneo=? ORDER BY i.puesto", t["id"])
        t["combates"] = db.todo("SELECT ronda,hueco,a,b,dice_a,dice_b,ganador,decidido FROM combates WHERE torneo=? ORDER BY ronda,hueco", t["id"])
        t["inscripcion"] = t["estado"] == "abierto" and not t["combates"]
        for j in t["jugadores"]:
            e = j.pop("equipo")
            if t["inscripcion"] and j["id"] != yo:
                del j["sot"]
            elif t["estado"] == "abierto":
                j["equipo"] = json.loads(e)
    return r

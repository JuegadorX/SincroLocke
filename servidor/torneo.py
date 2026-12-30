"""Torneos de Showdown del locke: el cuadro por SOT, los pases directos y los resultados que mandan los propios jugadores."""
import json, time

from .reglas import anotar

MINIMO, MAXIMO = 2, 64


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


def crear(c, L, por, equipos, nuevos):
    """`equipos`: [(usuario, sot, vivos)], ya de más a menos fuerte. El equipo queda apuntado: es con el que se juega todo el torneo."""
    ahora = int(time.time())
    t = c.execute("INSERT INTO torneos(locke,por,creado,momento,estado) VALUES(?,?,?,?,'abierto')", (L, por, ahora, ahora)).lastrowid
    for i, (u, n, mons) in enumerate(equipos, 1):
        c.execute("INSERT INTO inscritos VALUES(?,?,?,?,?)", (t, u, i, n, json.dumps(mons, ensure_ascii=False)))
    total = 1
    while total < len(equipos):
        total *= 2
    puesto = dict(enumerate((u for u, _, _ in equipos), 1))
    en = [puesto.get(x) for x in orden(total)]
    ronda, n = 1, total // 2
    while n:
        for i in range(n):
            c.execute("INSERT INTO combates(torneo,ronda,hueco,a,b) VALUES(?,?,?,?,?)", (t, ronda, i, *(en[2 * i:2 * i + 2] if ronda == 1 else (None, None))))
        ronda, n = ronda + 1, n // 2
    for i in range(total // 2):                # sin rival: pasa directo. Con este orden siempre son los primeros
        if en[2 * i + 1] is None:
            _pasa(c, t, 1, i, en[2 * i])
    anotar(c, L, por, "torneo", dict(jugadores=len(equipos)), nuevos)
    return t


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


def lista(db, L):
    """Los torneos del locke, el último primero. El equipo de cada uno solo va en el que se está jugando."""
    r = db.todo("SELECT id,creado,momento,estado,ganador FROM torneos WHERE locke=? AND estado<>'cancelado' ORDER BY id DESC LIMIT 40", L)
    for t in r:
        t["jugadores"] = db.todo("SELECT i.usuario id,u.nombre,i.puesto,i.sot,i.equipo FROM inscritos i JOIN usuarios u ON u.id=i.usuario WHERE i.torneo=? ORDER BY i.puesto", t["id"])
        for j in t["jugadores"]:
            e = j.pop("equipo")
            if t["estado"] == "abierto":
                j["equipo"] = json.loads(e)
        t["combates"] = db.todo("SELECT ronda,hueco,a,b,dice_a,dice_b,ganador,decidido FROM combates WHERE torneo=? ORDER BY ronda,hueco", t["id"])
    return r

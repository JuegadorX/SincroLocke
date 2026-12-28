"""Reglas del locke. Decide el servidor; el lanzador de cada jugador solo cuenta lo que ve."""
import json, time

# Tipos de combate del juego que no cuentan como encuentro ni como muerte
ENTRENADOR, ENLACE, FRENTE, PARQUE_COMPI, TUTORIAL, CASA_ENTRENADOR = 1, 4, 0x80, 0x200, 0x400, 0x2000
NO_SALVAJE = ENTRENADOR | ENLACE | FRENTE | PARQUE_COMPI | TUTORIAL | CASA_ENTRENADOR


def anotar(con, locke, usuario, tipo, datos, salida):
    ahora = int(time.time())
    c = con.execute("INSERT INTO historial(locke,usuario,momento,tipo,datos) VALUES(?,?,?,?,?)",
                    (locke, usuario, ahora, tipo, json.dumps(datos, ensure_ascii=False)))
    salida.append(dict(id=c.lastrowid, usuario=usuario, momento=ahora, tipo=tipo, datos=datos))


def aplicar(con, locke, usuario, envio, mapas):
    """Aplica un envío de un jugador dentro de una transacción. Devuelve lo nuevo que se ha anotado."""
    nuevo, L, U, ahora = [], locke["id"], usuario, int(time.time())
    con.execute("INSERT OR IGNORE INTO jugadores(locke,usuario) VALUES(?,?)", (L, U))
    j = con.execute("SELECT * FROM jugadores WHERE locke=? AND usuario=?", (L, U)).fetchone()
    nota = lambda tipo, **d: anotar(con, L, U, tipo, d, nuevo)

    if envio["trucos"]:
        nota("aviso_trucos")

    e = envio.get("estado")
    if e:
        if j["entrenador"] is None:
            nota("empieza", nombre=e["nombre"])
        elif j["entrenador"] != e["entrenador"]:
            nota("aviso_otra_partida", nombre=e["nombre"])
        elif j["tiempo"] is not None:
            if e["tiempo"] < j["tiempo"] - 3 and not any(s["tipo"] == "atras" for s in envio["sucesos"]):
                # Cerrar el juego poco después de guardar es normal; retroceder sin cerrarlo es cargar un estado
                leve = not envio["seguido"] and j["tiempo"] - e["tiempo"] <= 300
                nota("reinicio" if leve else "aviso_atras", de=j["tiempo"], a=e["tiempo"])
            elif not envio["seguido"] and e["tiempo"] > j["tiempo"] + 60:
                nota("aviso_hueco", de=j["tiempo"], a=e["tiempo"])

    def muere(m, lugar, rival):
        if m["huevo"]:
            return
        c = con.execute("INSERT OR IGNORE INTO muertes(locke,usuario,uid,especie,mote,nivel,lugar,rival,momento) VALUES(?,?,?,?,?,?,?,?,?)",
                        (L, U, m["uid"], m["especie"], m["mote"], m["nivel"], lugar, rival, ahora))
        if c.rowcount:
            nota("muerte", uid=m["uid"], especie=m["especie"], mote=m["mote"], nivel=m["nivel"], lugar=lugar, rival=rival)

    def captura(uid):
        c = con.execute("UPDATE encuentros SET capturado=1 WHERE locke=? AND usuario=? AND uid=? AND capturado=0 AND anulado=0", (L, U, uid))
        if c.rowcount:
            f = con.execute("SELECT lugar,especie,nivel FROM encuentros WHERE locke=? AND usuario=? AND uid=? AND anulado=0", (L, U, uid)).fetchone()
            nota("captura", uid=uid, **dict(f))

    for s in envio["sucesos"]:
        lugar = mapas[s["mapa"]]
        if s["tipo"] == "encuentro":
            m = s["mon"]
            if s["clase"] & NO_SALVAJE or not lugar or (locke["desde_bolas"] and not s["bolas"]):
                continue
            c = con.execute("INSERT OR IGNORE INTO encuentros(locke,usuario,lugar,uid,especie,nivel,shiny,momento) VALUES(?,?,?,?,?,?,?,?)",
                            (L, U, lugar, m["uid"], m["especie"], m["nivel"], m["shiny"], ahora))
            if c.rowcount:
                nota("encuentro", uid=m["uid"], especie=m["especie"], nivel=m["nivel"], lugar=lugar, shiny=m["shiny"])
        elif s["tipo"] == "captura":
            f = con.execute("SELECT uid FROM encuentros WHERE locke=? AND usuario=? AND lugar=? AND anulado=0", (L, U, lugar)).fetchone()
            if f and f["uid"] != s["uid"]:
                nota("aviso_captura_extra", uid=s["uid"], lugar=lugar)
            else:
                captura(s["uid"])
        elif s["tipo"] == "muerte":
            muere(s["mon"], lugar, s["rival"] or None)
        elif s["tipo"] == "atras":
            nota("aviso_atras", de=s["de"], a=s["a"])
        elif s["tipo"] == "activo":
            f = con.execute("SELECT especie,mote FROM muertes WHERE locke=? AND usuario=? AND uid=? AND anulado=0", (L, U, s["uid"])).fetchone()
            if f:
                nota("aviso_muerto_usado", uid=s["uid"], **dict(f))

    if e:
        for m in e["equipo"]:
            if m.get("ps_max") and not m["ps"] and not e["en_combate"]:
                muere(m, mapas[e["mapa"]], None)
            captura(m["uid"])
        con.execute("UPDATE jugadores SET entrenador=?,tiempo=?,estado=? WHERE locke=? AND usuario=?",
                    (e["entrenador"], e["tiempo"], json.dumps(e, ensure_ascii=False), L, U))
    if "cajas" in envio:
        con.execute("UPDATE jugadores SET cajas=? WHERE locke=? AND usuario=?", (json.dumps(envio["cajas"], ensure_ascii=False), L, U))
    con.execute("UPDATE jugadores SET visto=? WHERE locke=? AND usuario=?", (ahora, L, U))
    return nuevo

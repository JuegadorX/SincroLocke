"""Reglas del locke. Decide el servidor; la app de cada jugador solo cuenta lo que ve."""
import json, time

from .validar import CARAMELO, REPARTIR

# Tipos de combate del juego que no cuentan como encuentro ni como muerte
ENTRENADOR, ENLACE, FRENTE, PARQUE_COMPI, TUTORIAL, CASA_ENTRENADOR = 1, 4, 0x80, 0x200, 0x400, 0x2000
NO_SALVAJE = ENTRENADOR | ENLACE | FRENTE | PARQUE_COMPI | TUTORIAL | CASA_ENTRENADOR
DESTELLO = 148
ARBOL = 184                                           # la Ruta 36: el único Pokémon de evento que se puede devolver
CARAMELOS = 10                                        # Carameloraros por cada medalla


def anotar(con, locke, usuario, tipo, datos, salida):
    ahora = int(time.time())
    c = con.execute("INSERT INTO historial(locke,usuario,momento,tipo,datos) VALUES(?,?,?,?,?)",
                    (locke, usuario, ahora, tipo, json.dumps(datos, ensure_ascii=False)))
    salida.append(dict(id=c.lastrowid, usuario=usuario, momento=ahora, tipo=tipo, datos=datos))


def _suyos(con, L, U):
    """Lo que tenía en el equipo y en las cajas la última vez que envió algo."""
    j = con.execute("SELECT estado,cajas FROM jugadores WHERE locke=? AND usuario=?", (L, U)).fetchone()
    if not j:
        return []
    return json.loads(j["estado"] or "{}").get("equipo", []) + [m for c in json.loads(j["cajas"] or "[]") for m in c["mons"]]


def pariente(con, L, U, especie, lineas, menos=(), hasta=None):
    """Especie de su misma línea evolutiva que el jugador ya tenía, viva o muerta, o None. `hasta`: (id, momento) del encuentro que se juzga."""
    n, t = hasta or (2**62, 2**62)
    tenia = [m["especie"] for m in _suyos(con, L, U) if not m["huevo"] and m["uid"] not in menos]
    tenia += [f["especie"] for f in con.execute("SELECT especie,uid FROM encuentros WHERE locke=? AND usuario=? AND capturado=1 AND anulado IN (0,3) AND id<?", (L, U, n)) if f["uid"] not in menos]
    tenia += [f["especie"] for f in con.execute("SELECT especie,uid FROM muertes WHERE locke=? AND usuario=? AND anulado=0 AND momento<=?", (L, U, t)) if f["uid"] not in menos]
    return next((x for x in tenia if lineas[x] == lineas[especie]), None)


def era_repetido(con, locke, aviso, por, lineas):
    """El administrador aclara un aviso de segunda captura: el primero de la ruta era un repetido. Devuelve lo anotado, o por qué no puede ser."""
    L, U, d = locke, aviso["usuario"], json.loads(aviso["datos"])
    if con.execute("SELECT 1 FROM historial WHERE locke=? AND tipo IN ('repetido','descartado') AND json_extract(datos,'$.aviso')=?", (L, aviso["id"])).fetchone():
        return "Ese aviso ya estaba aclarado."
    f = con.execute("SELECT * FROM encuentros WHERE locke=? AND usuario=? AND lugar=? AND anulado=0", (L, U, d["lugar"])).fetchone()
    if not f:
        return "El primer encuentro de esa ruta está anulado: no hay nada que aclarar."
    if f["capturado"]:
        return "El primero de esa ruta también está capturado, así que no se lo saltó."
    # Lo que consiguió después no cuenta como algo que ya tuviera
    luego = {x["uid"] for x in con.execute("SELECT uid FROM encuentros WHERE locke=? AND usuario=? AND id>=?", (L, U, f["id"]))}
    luego |= {x[0] for x in con.execute("SELECT json_extract(datos,'$.uid') FROM historial WHERE locke=? AND usuario=? AND tipo='aviso_captura_extra' AND momento>=?", (L, U, f["momento"]))}
    tenia = pariente(con, L, U, f["especie"], lineas, luego, (f["id"], f["momento"]))
    if not tenia:
        return "No consta que ya tuviera ninguno de esa línea evolutiva."
    m = next((m for m in _suyos(con, L, U) if m["uid"] == d["uid"]), None)
    if not m:
        return "El que capturó ya no está en su equipo ni en sus cajas."
    nuevo = []
    con.execute("UPDATE encuentros SET anulado=2,repetido=? WHERE id=?", (tenia, f["id"]))
    con.execute("INSERT INTO encuentros(locke,usuario,lugar,uid,especie,nivel,shiny,momento,capturado) VALUES(?,?,?,?,?,?,?,?,1)",
                (L, U, d["lugar"], m["uid"], m["especie"], m["nivel_captura"] or m["nivel"], m["shiny"], aviso["momento"]))
    anotar(con, L, U, "repetido", dict(aviso=aviso["id"], lugar=d["lugar"], especie=f["especie"], tenia=tenia, cual=m["especie"], por=por), nuevo)
    return nuevo


def _clonados(con, L, U, mons):
    """Los que ya cambió con otro jugador y vuelve a tener: ha seguido desde una partida de antes del intercambio."""
    dados = {}
    for x in con.execute("SELECT id,de,a,doy,pido FROM intercambios WHERE locke=? AND estado='hecho' AND ? IN (de,a) ORDER BY momento,id", (L, U)):
        sale, entra = (json.loads(x[k]) for k in (("doy", "pido") if x["de"] == U else ("pido", "doy")))
        dados[sale["uid"]] = dict(sale, trato=x["id"])
        dados.pop(entra["uid"], None)
    ya = {(f[0], f[1]) for f in con.execute("SELECT json_extract(datos,'$.trato'),json_extract(datos,'$.uid') FROM historial WHERE locke=? AND usuario=? AND tipo='aviso_clon'", (L, U))} if dados else ()
    return [dados[u] for u in {m["uid"] for m in mons} if u in dados and (dados[u]["trato"], u) not in ya]


def _huevos(con, L, U, mons, nota):
    """Apunta lo que ha salido de los huevos: el juego les pone nivel de captura 0. Al historial solo va lo que antes se vio como huevo."""
    abiertos = [m for m in mons if not m["huevo"] and not m["nivel_captura"]]
    if not abiertos:
        return
    ya = {f["uid"]: f["origen"] for f in con.execute("SELECT uid,origen FROM huevos WHERE locke=?", (L,))}
    nuevos = [m for m in abiertos if m["uid"] not in ya]
    eran = {m["uid"] for m in _suyos(con, L, U) if m["huevo"]} if nuevos else ()
    for m in nuevos:
        if con.execute("INSERT OR IGNORE INTO huevos VALUES(?,?,?,?,?,?,?)", (L, U, m["uid"], m["especie"], m["shiny"], m["lugar"], m.get("origen"))).rowcount and m["uid"] in eran:
            nota("huevo", uid=m["uid"], especie=m["especie"], lugar=m["lugar"], shiny=m["shiny"])
    for m in abiertos:
        if m.get("origen") and m["uid"] in ya and ya[m["uid"]] is None:
            con.execute("UPDATE huevos SET origen=? WHERE locke=? AND uid=?", (m["origen"], L, m["uid"]))


def _hasta(regalos, t):
    """Los regalos tal como estaban en ese momento de la partida."""
    return [dict(x, fin=x["fin"] if x["fin"] is not None and x["fin"] <= t else None) for x in regalos if x["tiempo"] <= t]


def aplicar(con, locke, usuario, envio, mapas, lineas, topes):
    """Aplica un envío de un jugador dentro de una transacción. Devuelve lo nuevo que se ha anotado."""
    nuevo, L, U, ahora = [], locke["id"], usuario, int(time.time())
    con.execute("INSERT OR IGNORE INTO jugadores(locke,usuario) VALUES(?,?)", (L, U))
    j = con.execute("SELECT * FROM jugadores WHERE locke=? AND usuario=?", (L, U)).fetchone()
    nota = lambda tipo, **d: anotar(con, L, U, tipo, d, nuevo)

    if envio["trucos"]:
        nota("aviso_trucos")

    e = envio.get("estado")
    regalos = json.loads(j["regalos"] or "[]") if not e or j["entrenador"] == e["entrenador"] else []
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
        c = con.execute("UPDATE encuentros SET capturado=1 WHERE locke=? AND usuario=? AND uid=? AND capturado=0 AND anulado IN (0,3)", (L, U, uid))
        if c.rowcount:
            f = con.execute("SELECT lugar,especie,nivel,anulado FROM encuentros WHERE locke=? AND usuario=? AND uid=? AND anulado IN (0,3)", (L, U, uid)).fetchone()
            nota("captura", uid=uid, lugar=f["lugar"], especie=f["especie"], nivel=f["nivel"], **({"evento": True} if f["anulado"] else {}))

    def medalla(i, equipo):
        """El equipo es el de antes del combate contra el líder: subir de nivel en esa pelea vale. Sin equipo, no se ha podido comprobar."""
        if con.execute("SELECT 1 FROM historial WHERE locke=? AND usuario=? AND tipo='medalla' AND json_extract(datos,'$.medalla')=?", (L, U, i)).fetchone():
            return
        tope = topes[i]["nivel"]
        nota("medalla", medalla=i, tope=tope, maximo=max((m["nivel"] for m in equipo), default=None))
        pasados = [dict(especie=m["especie"], mote=m["mote"], nivel=m["nivel"]) for m in equipo if m["nivel"] > tope]
        if pasados:
            nota("aviso_nivel", medalla=i, tope=tope, mons=pasados)

    for s in envio["sucesos"]:
        lugar = mapas[s["mapa"]]
        if s["tipo"] == "encuentro":
            m = s["mon"]
            if s["clase"] & NO_SALVAJE or not lugar or (locke["desde_bolas"] and not s["bolas"]):
                continue
            if s.get("evento"):               # los de evento son legales aparte: ni gastan la ruta ni dan aviso al capturarlos
                if not con.execute("SELECT 1 FROM encuentros WHERE locke=? AND usuario=? AND uid=? AND anulado=3", (L, U, m["uid"])).fetchone():
                    con.execute("INSERT INTO encuentros(locke,usuario,lugar,uid,especie,nivel,shiny,momento,anulado) VALUES(?,?,?,?,?,?,?,?,3)",
                                (L, U, lugar, m["uid"], m["especie"], m["nivel"], m["shiny"], ahora))
                    nota("evento", uid=m["uid"], especie=m["especie"], nivel=m["nivel"], lugar=lugar, shiny=m["shiny"])
                continue
            f = con.execute("SELECT id,uid,especie,capturado,repetido FROM encuentros WHERE locke=? AND usuario=? AND lugar=? AND anulado=0", (L, U, lugar)).fetchone()
            if f:
                if f["uid"] == m["uid"] or f["capturado"] or not f["repetido"]:
                    continue
                if con.execute("SELECT 1 FROM encuentros WHERE locke=? AND usuario=? AND lugar=? AND uid=? AND anulado=2", (L, U, lugar, m["uid"])).fetchone():
                    continue                  # uno que ya se saltó y vuelve a salir al repetirse un envío
                # Norma de los repetidos: el anterior era de una línea que ya tenía y lo ha dejado pasar, así que cuenta este
                con.execute("UPDATE encuentros SET anulado=2 WHERE id=?", (f["id"],))
                nota("repetido", especie=f["especie"], lugar=lugar, tenia=f["repetido"])
            tenia = pariente(con, L, U, m["especie"], lineas, {m["uid"]})
            con.execute("INSERT INTO encuentros(locke,usuario,lugar,uid,especie,nivel,shiny,momento,repetido) VALUES(?,?,?,?,?,?,?,?,?)",
                        (L, U, lugar, m["uid"], m["especie"], m["nivel"], m["shiny"], ahora, tenia))
            nota("encuentro", uid=m["uid"], especie=m["especie"], nivel=m["nivel"], lugar=lugar, shiny=m["shiny"], **({"tenia": tenia} if tenia else {}))
        elif s["tipo"] == "captura":
            f = con.execute("SELECT uid FROM encuentros WHERE locke=? AND usuario=? AND lugar=? AND anulado=0", (L, U, lugar)).fetchone()
            suelto = con.execute("SELECT 1 FROM encuentros WHERE locke=? AND usuario=? AND uid=? AND anulado=3", (L, U, s["uid"])).fetchone()
            if f and f["uid"] != s["uid"] and not suelto:
                nota("aviso_captura_extra", uid=s["uid"], lugar=lugar)
            else:
                captura(s["uid"])
        elif s["tipo"] == "muerte":
            muere(s["mon"], lugar, s["rival"] or None)
        elif s["tipo"] == "atras":
            nota("aviso_atras", de=s["de"], a=s["a"])
            regalos = _hasta(regalos, s["a"])
        elif s["tipo"] == "regalo":
            if not any((x["objeto"], x["tiempo"]) == (s["objeto"], s["tiempo"]) for x in regalos):
                regalos.append(dict(objeto=s["objeto"], tiempo=s["tiempo"], prestada=s["prestada"], fin=None, cuantos=s.get("cuantos", 1)))
                nota("regalo", objeto=s["objeto"], cuantos=s.get("cuantos", 1))
        elif s["tipo"] == "gastada":
            regalos = [dict(x, fin=s["tiempo"]) if x["prestada"] and x["fin"] is None and x["objeto"] == s["objeto"] else x for x in regalos]
        elif s["tipo"] == "devuelto":
            if j["devolver"] and con.execute("UPDATE jugadores SET devolver=NULL WHERE locke=? AND usuario=? AND devolver IS NOT NULL", (L, U)).rowcount:
                nota("devuelto", lugar=ARBOL, por=j["devolver"], estaba=s["estaba"])
        elif s["tipo"] == "medalla":
            medalla(s["medalla"], s["equipo"])
        elif s["tipo"] == "activo":
            f = con.execute("SELECT especie,mote FROM muertes WHERE locke=? AND usuario=? AND uid=? AND anulado=0", (L, U, s["uid"])).fetchone()
            if f:
                nota("aviso_muerto_usado", uid=s["uid"], **dict(f))

    _huevos(con, L, U, (e["equipo"] if e else []) + [m for c in envio.get("cajas", ()) for m in c["mons"]], nota)
    if e:
        if j["estado"] and j["entrenador"] == e["entrenador"] and len(envio["sucesos"]) < 100:       # la ganó fuera
            for i in range(16):
                if e["medallas"] & ~json.loads(j["estado"])["medallas"] & 1 << i:
                    medalla(i, [])
        for m in e["equipo"]:
            if m.get("ps_max") and not m["ps"] and not e["en_combate"]:
                muere(m, mapas[e["mapa"]], None)
            captura(m["uid"])
        con.execute("UPDATE jugadores SET entrenador=?,tiempo=?,estado=?,regalos=? WHERE locke=? AND usuario=?",
                    (e["entrenador"], e["tiempo"], json.dumps(e, ensure_ascii=False), json.dumps(_hasta(regalos, e["tiempo"])), L, U))
    for m in _clonados(con, L, U, (e["equipo"] if e else []) + [m for c in envio.get("cajas", ()) for m in c["mons"]]):
        nota("aviso_clon", uid=m["uid"], especie=m["especie"], mote=m["mote"], trato=m["trato"])
    if "cajas" in envio:
        con.execute("UPDATE jugadores SET cajas=? WHERE locke=? AND usuario=?", (json.dumps(envio["cajas"], ensure_ascii=False), L, U))
    con.execute("UPDATE jugadores SET visto=? WHERE locke=? AND usuario=?", (ahora, L, U))
    return nuevo


def _regalos(con, L, U):
    """Qué tiene que ponerle la app en la mochila, y qué MT prestada enseña Destello ahora. Si vuelve a un punto de antes de recibirlos, se le dan otra vez."""
    j = con.execute("SELECT estado,cajas,regalos FROM jugadores WHERE locke=? AND usuario=?", (L, U)).fetchone()
    dados, suyos, r = json.loads(j["regalos"] or "[]"), _suyos(con, L, U), []
    if j["cajas"]:                            # si no, aún no se sabe qué tiene en el PC
        muertos = {f["uid"] for f in con.execute("SELECT uid FROM muertes WHERE locke=? AND usuario=? AND anulado=0", (L, U))}
        con_destello = [m["uid"] in muertos for m in suyos if DESTELLO in m["movs"]]
        mts = sum(x["objeto"] not in (CARAMELO, REPARTIR) for x in dados)
        if not any(x["objeto"] == REPARTIR for x in dados) and not any(m["objeto"] == REPARTIR for m in suyos):
            r.append("repartir")
        if not mts or all(con_destello) and mts <= len(con_destello):       # la MT se gasta: otra más por cada uno que lo sabía y ha muerto
            r.append("destello")
    tocan = CARAMELOS * json.loads(j["estado"])["medallas"].bit_count()        # por todas las medallas que lleva, también las de antes de que existiera el regalo
    faltan = tocan - sum(x.get("cuantos", 1) for x in dados if x["objeto"] == CARAMELO)
    return dict(dar=r, caramelos=max(0, faltan), prestada=next((x["objeto"] for x in dados if x["prestada"] and x["fin"] is None), None))


def recordar(con, locke, usuario, envio, mapas, salvajes):
    """Lo que la app le tiene que decir ahora al jugador: si le falta el Pokémon de esta ruta, si el que ha salido es el que cuenta y qué objetos darle."""
    e, L, U = envio.get("estado"), locke["id"], usuario
    if not e:
        return {}
    lugar = mapas[e["mapa"]]
    r = dict(lugar=lugar, devolver=bool(con.execute("SELECT devolver FROM jugadores WHERE locke=? AND usuario=?", (L, U)).fetchone()[0]), **_regalos(con, L, U))
    s = next((s for s in reversed(envio["sucesos"]) if s["tipo"] == "encuentro"), None)
    if s and e["en_combate"]:
        f = con.execute("SELECT uid,especie,lugar,repetido tenia,anulado=3 evento FROM encuentros WHERE locke=? AND usuario=? AND lugar=? AND uid=? AND anulado IN (0,3) AND capturado=0",
                        (L, U, mapas[s["mapa"]], s["mon"]["uid"])).fetchone()
        if f:
            r["encuentro"] = {k: f[k] for k in f.keys() if k != "evento"} | ({"evento": True} if f["evento"] else {})
    if lugar and salvajes[e["mapa"]] and (e["bolas"] or not locke["desde_bolas"]):
        f = con.execute("SELECT capturado,repetido FROM encuentros WHERE locke=? AND usuario=? AND lugar=? AND anulado=0", (L, U, lugar)).fetchone()
        if not f or f["repetido"] and not f["capturado"]:
            r["falta"] = dict(hierba=salvajes[e["mapa"]] == 2, repetido=f["repetido"] if f else None)
    return r

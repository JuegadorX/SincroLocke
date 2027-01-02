"""Servidor de Sincrolocke. Escucha solo en 127.0.0.1; Tailscale Funnel pone delante el HTTPS."""
import asyncio, contextlib, hashlib, json, logging, mimetypes, os, re, secrets, time
from urllib.parse import urlsplit

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import aprende as saber, torneo as cuadro, tratos, validar as v
from .db import Base
from .fuerza import estadisticas, sot, vivos
from .pantallas import ESPERA_JUGADOR, ESPERA_MIRON, MAX_IMAGEN, Pantallas
from .reglas import ARBOL, anotar, aplicar, era_repetido, recordar
from .seguridad import Limite, cifrar_clave, comprobar_clave, huella, token_nuevo

log = logging.getLogger("sincrolocke")
AQUI = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(AQUI, "web")
MAPAS, LINEAS, TOPES, SALVAJES = (json.load(open(os.path.join(WEB, "tablas.json"), encoding="utf8"))[k] for k in ("mapas", "lineas", "topes", "salvajes"))
COOKIE = "__Host-sincrolocke"
DIA = 86400
MAX_PARCHE = 128 * 2**20
MAX_ROMS = 64                                 # por locke
MAX_CUENTAS = 200                             # el registro es abierto: que nadie llene la base de datos
MAGIA = b"SLKP1\n"
SAV = 512 * 1024
MAX_PARTIDA = 12 * 2**20                     # un punto guardado comprimido ocupa unos 2 MB
ARROBA = re.compile(r"(?<![A-Za-z0-9_@-])@([A-Za-z0-9_-]{3,20})(?![A-Za-z0-9_-])")
A_TODOS = {"everyone", "all", "todos"}
MAX_MENSAJES = 1000                           # del chat de cada locke: al pasarse, se van los más antiguos
MAX_DISPOSITIVOS = 5                          # por cuenta: ordenador, móvil…

CABECERAS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; font-src 'self'; "
                               "img-src 'self' https://raw.githubusercontent.com/PokeAPI/; media-src https://raw.githubusercontent.com/PokeAPI/; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Strict-Transport-Security": "max-age=31536000",
}
# Solo la página para jugar ejecuta WebAssembly (el emulador). De fuera solo carga las imágenes y los gritos de los Pokémon. El resto de la web sigue sin permitirlo.
CSP_JUGAR = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' https://raw.githubusercontent.com/PokeAPI/; media-src https://raw.githubusercontent.com/PokeAPI/; "
           "manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("application/manifest+json", ".webmanifest")


def menciona(texto, nombre):
    """¿Lleva una @ para ese usuario o para todos?"""
    a = {x.lower() for x in ARROBA.findall(texto)}
    return bool((a | {x.rstrip("-_") for x in a}) & (A_TODOS | {nombre.lower()}))


class Seguro:
    """Cabeceras de seguridad, comprobación de Host y barrera anti-CSRF para todo lo que modifica algo."""

    def __init__(self, app, hosts):
        self.app, self.hosts = app, hosts

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        cab = {k.decode("latin1"): val.decode("latin1") for k, val in scope["headers"]}

        async def enviar(m):
            if m["type"] == "http.response.start":
                puestas = {k.lower() for k, _ in m["headers"]}
                extra = dict(CABECERAS)
                if scope["path"].startswith("/jugar/"):
                    extra["Content-Security-Policy"] = CSP_JUGAR
                if b"cache-control" not in puestas:
                    extra["Cache-Control"] = "no-store" if scope["path"].startswith("/api/") else "no-cache"
                m["headers"] = list(m["headers"]) + [(k.lower().encode(), x.encode()) for k, x in extra.items()]
            await send(m)

        host = cab.get("host", "")
        motivo = None
        if self.hosts and host.rsplit(":", 1)[0].lower() not in self.hosts:
            motivo = "host"
        elif scope["method"] not in ("GET", "HEAD"):
            origen = cab.get("origin")
            # La cabecera propia no la puede poner un formulario de otra web; el origen, si viene, debe ser el nuestro.
            if cab.get("x-sincrolocke") != "1" or (origen and urlsplit(origen).netloc.lower() != host.lower()):
                motivo = "origen"
        if motivo:
            return await JSONResponse({"error": "Petición no permitida"}, 403)(scope, receive, enviar)
        await self.app(scope, receive, enviar)


async def cuerpo(req, maximo):
    if not req.headers.get("content-type", "").startswith("application/json"):
        raise HTTPException(415, "Se esperaba JSON")
    d = bytearray()
    async for t in req.stream():
        d += t
        if len(d) > maximo:
            raise HTTPException(413, "Demasiados datos")
    try:
        return json.loads(d)
    except (ValueError, RecursionError):
        raise HTTPException(400, "JSON no válido")


def crear_app(carpeta, hosts=()):
    db = Base(carpeta)
    oyentes = {}                                  # locke -> {cola: usuario}
    lim_ip, lim_usuario = Limite(15, 300), Limite(40, 3600)
    lim_registro, lim_pase = Limite(10, 3600), Limite(30, 3600)
    lim_datos, lim_parche = Limite(120, 60), Limite(20, 3600)
    lim_partida = Limite(90, 600)
    lim_chat, lim_trato = Limite(20, 60), Limite(30, 60)
    lim_pantalla, lim_mirar, lim_espera = Limite(900, 60), Limite(1500, 60), Limite(60, 60)
    pantallas = Pantallas()

    def ip(req):
        # uvicorn solo escucha en 127.0.0.1, así que X-Forwarded-For lo ha escrito el propio Tailscale
        return (req.headers.get("x-forwarded-for") or (req.client.host if req.client else "?")).split(",")[-1].strip()

    def buscar(token, tipo):
        if not token or len(token) > 100:
            return None
        return db.uno("SELECT u.id,u.nombre,u.admin FROM sesiones s JOIN usuarios u ON u.id=s.usuario WHERE s.huella=? AND s.tipo=? AND s.caduca>?",
                      huella(token), tipo, int(time.time()))

    def quien(req, admin=False):
        u = buscar(req.cookies.get(COOKIE), "web")
        if not u:
            raise HTTPException(401, "Entra con tu cuenta")
        if admin and not u["admin"]:
            raise HTTPException(403, "Solo para el administrador")
        return u

    def quien_cliente(req):
        if not req.headers.get("user-agent"):     # cualquier navegador lo manda; el lanzador de melonDS que hubo hasta la 1.12 no
            raise HTTPException(403, "El lanzador ya no se usa. Entra en la web y pulsa Jugar: ahora se juega en el navegador.")
        t = req.headers.get("authorization", "")
        u = buscar(t[7:], "cliente") if t.startswith("Bearer ") else None
        if not u:
            raise HTTPException(401, "Vuelve a entrar con tu cuenta")
        return u

    def mira(req):
        """Para ver un locke y su chat vale también el token de la app, pero con él nadie es administrador."""
        return dict(quien_cliente(req), admin=0) if "authorization" in req.headers else quien(req)

    def cualquiera(req):
        return quien_cliente(req) if "authorization" in req.headers else quien(req)

    def miembro(u, locke):
        return bool(db.uno("SELECT 1 FROM miembros WHERE locke=? AND usuario=?", locke, u["id"]))

    def el_locke(req, u):
        """Quien no está dentro recibe lo mismo que si el locke no existiera."""
        l = db.uno("SELECT * FROM lockes WHERE id=?", req.path_params["id"])
        if not l or not (u["admin"] or miembro(u, l["id"])):
            raise HTTPException(404, "Ese locke no existe")
        return l

    def abrir(usuario, tipo, dias):
        t, ahora = token_nuevo(), int(time.time())
        with db.tx() as c:
            c.execute("DELETE FROM sesiones WHERE caduca<?", (ahora,))
            c.execute("INSERT INTO sesiones VALUES(?,?,?,?)", (huella(t), usuario, tipo, ahora + dias * DIA))
        return t

    def con_cookie(datos, token):
        r = JSONResponse(datos)
        r.set_cookie(COOKIE, token, max_age=30 * DIA, path="/", secure=True, httponly=True, samesite="strict")
        return r

    def avisar(locke, nuevos):
        for cola in list(oyentes.get(locke, ())):
            for n in nuevos or [None]:
                with contextlib.suppress(asyncio.QueueFull):
                    cola.put_nowait(n)

    async def credenciales(req):
        d = v.dic(await cuerpo(req, 4096), dict(usuario=lambda x: v.texto(x, 40), clave=lambda x: v.texto(x, 200)))
        if not lim_ip.permite(ip(req)) or not lim_usuario.permite(d["usuario"].lower()):
            raise HTTPException(429, "Demasiados intentos. Espera unos minutos.")
        u = db.uno("SELECT id,nombre,admin,clave FROM usuarios WHERE nombre=?", d["usuario"])
        if not await run_in_threadpool(comprobar_clave, d["clave"], u and u["clave"]):
            raise HTTPException(401, "Usuario o contraseña incorrectos")
        return u

    # --- cuentas ---
    async def entrar(req):
        u = await credenciales(req)
        return con_cookie(dict(id=u["id"], nombre=u["nombre"], admin=bool(u["admin"])), abrir(u["id"], "web", 30))

    def dispositivo(u):
        with db.tx() as c:                        # se quedan los últimos dispositivos
            c.execute("DELETE FROM sesiones WHERE usuario=? AND tipo='cliente' AND huella NOT IN "
                      "(SELECT huella FROM sesiones WHERE usuario=? AND tipo='cliente' ORDER BY caduca DESC, rowid DESC LIMIT ?)", (u["id"], u["id"], MAX_DISPOSITIVOS - 1))
        return JSONResponse(dict(token=abrir(u["id"], "cliente", 90), nombre=u["nombre"]))

    async def entrar_cliente(req):
        return dispositivo(await credenciales(req))

    async def pase(req):
        """Quien ya ha entrado en la web juega sin volver a escribir la contraseña."""
        u = quien(req)
        if not lim_pase.permite(u["id"]):
            raise HTTPException(429, "Demasiados intentos. Espera unos minutos.")
        return dispositivo(u)

    async def registro(req):
        """Abierto a cualquiera, pero una cuenta nueva solo ve los lockes públicos. En los demás la tiene que meter el administrador."""
        d = v.dic(await cuerpo(req, 4096), dict(usuario=v.usuario, clave=v.clave))
        if not lim_registro.permite(ip(req)):
            raise HTTPException(429, "Demasiadas cuentas nuevas desde tu conexión. Prueba dentro de una hora.")

        def comprobar(uno):
            if uno("SELECT 1 FROM usuarios WHERE nombre=?", d["usuario"]):
                raise HTTPException(409, "Ese nombre ya está cogido")
            if uno("SELECT count(*) n FROM usuarios")["n"] >= MAX_CUENTAS:
                raise HTTPException(403, "No caben más cuentas. Avisa al administrador.")
        comprobar(db.uno)
        clave = await run_in_threadpool(cifrar_clave, d["clave"])
        with db.tx() as c:
            comprobar(db.uno)
            n = c.execute("INSERT INTO usuarios(nombre,clave,creado) VALUES(?,?,?)", (d["usuario"], clave, int(time.time()))).lastrowid
        return con_cookie(dict(id=n, nombre=d["usuario"], admin=False), abrir(n, "web", 30))

    async def salir(req):
        with db.tx() as c:
            c.execute("DELETE FROM sesiones WHERE huella=?", (huella(req.cookies.get(COOKIE, "")),))
        r = JSONResponse({})
        r.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
        return r

    async def yo(req):
        u = quien(req)
        return JSONResponse(dict(id=u["id"], nombre=u["nombre"], admin=bool(u["admin"])))

    # --- lockes ---
    # En un locke con ROM distintas, cada uno recibe los datos de la suya. La app no nota la diferencia.
    LISTA = ("SELECT l.id,l.nombre,l.desde_bolas,l.creado," + ",".join(f"COALESCE(l.{k},r.{k}) {k}" for k in ("parche_sha", "base_sha", "final_sha", "final_tam")) +
             ",(SELECT group_concat(final_sha) FROM roms_antes WHERE locke=l.id AND nueva_sha=r.final_sha) antes"
             ",(SELECT count(*) FROM miembros WHERE locke=l.id) jugadores,(SELECT count(*) FROM roms WHERE locke=l.id) roms "
             "FROM lockes l LEFT JOIN roms r ON r.locke=l.id AND r.usuario=? WHERE ? OR l.id IN (SELECT locke FROM miembros WHERE usuario=?) ORDER BY l.id DESC")

    def repartir(c, locke):
        """Da una ROM libre, al azar, a cada jugador que aún no tenga."""
        libres = c.execute("SELECT id FROM roms WHERE locke=? AND usuario IS NULL ORDER BY random()", (locke,)).fetchall()
        faltan = c.execute("SELECT usuario FROM miembros WHERE locke=? AND usuario NOT IN (SELECT usuario FROM roms WHERE locke=? AND usuario IS NOT NULL) ORDER BY rowid", (locke, locke)).fetchall()
        for r, u in zip(libres, faltan):
            c.execute("UPDATE roms SET usuario=? WHERE id=?", (u["usuario"], r["id"]))

    async def lockes(req):
        if req.method == "GET":
            u = cualquiera(req)
            # El administrador ve todos en la web; en la app, como cualquiera, solo donde juega
            todos = u["admin"] and "authorization" not in req.headers
            return JSONResponse(db.todo(LISTA, u["id"], bool(todos), u["id"]))
        u = quien(req, admin=True)
        d = v.dic(await cuerpo(req, 4096), dict(nombre=lambda x: v.texto(x.strip() if type(x) is str else x, 40, 1), desde_bolas=v.booleano, publico=v.booleano), ("publico",))
        with db.tx() as c:
            n = c.execute("SELECT COALESCE(max(id),0)+1 n FROM (SELECT id FROM lockes UNION SELECT locke FROM borrados)").fetchone()["n"]
            c.execute("INSERT INTO lockes(id,nombre,desde_bolas,publico,creado) VALUES(?,?,?,?,?)", (n, d["nombre"], d["desde_bolas"], d.get("publico", False), int(time.time())))
            c.execute("INSERT INTO miembros VALUES(?,?)", (n, u["id"]))
        return JSONResponse(dict(id=n))

    # Lockes públicos a los que esta cuenta puede entrar sola. `plazas` va vacío si todos juegan la misma ROM.
    PUBLICOS = ("SELECT l.id,l.nombre,(SELECT count(*) FROM miembros WHERE locke=l.id) jugadores,"
                "CASE WHEN l.parche IS NULL THEN (SELECT count(*) FROM roms WHERE locke=l.id AND (usuario IS NULL OR usuario=?1)) END plazas "
                "FROM lockes l WHERE l.publico AND (l.parche IS NOT NULL OR EXISTS(SELECT 1 FROM roms WHERE locke=l.id)) "
                "AND l.id NOT IN (SELECT locke FROM miembros WHERE usuario=?1) AND l.id NOT IN (SELECT locke FROM vetados WHERE usuario=?1) ORDER BY l.id DESC")

    async def publicos(req):
        return JSONResponse(db.todo(PUBLICOS, cualquiera(req)["id"]))

    async def unirse(req):
        u, n = cualquiera(req), req.path_params["id"]
        with db.tx() as c:
            l = next((f for f in c.execute(PUBLICOS, (u["id"],)) if f["id"] == n), None)
            if not l:
                raise HTTPException(404, "Ese locke no existe")
            c.execute("INSERT INTO miembros VALUES(?,?)", (n, u["id"]))
            repartir(c, n)
            if l["plazas"] is not None and not c.execute("SELECT 1 FROM roms WHERE locke=? AND usuario=?", (n, u["id"])).fetchone():
                raise HTTPException(409, "No quedan plazas en este locke. Avisa al administrador.")
        avisar(n, [])
        return JSONResponse({})

    async def publico(req):
        l = el_locke(req, quien(req, admin=True))
        d = v.dic(await cuerpo(req, 4096), dict(publico=v.booleano))
        with db.tx() as c:
            c.execute("UPDATE lockes SET publico=? WHERE id=?", (d["publico"], l["id"]))
        return JSONResponse({})

    async def permitir(req):
        l = el_locke(req, quien(req, admin=True))
        d = v.dic(await cuerpo(req, 4096), dict(intercambios=v.booleano))
        with db.tx() as c:
            c.execute("UPDATE lockes SET intercambios=? WHERE id=?", (d["intercambios"], l["id"]))
        avisar(l["id"], [])
        return JSONResponse({})

    async def intercambio(req):
        """Proponer uno, o aceptarlo, cancelarlo y hacerlo. Al aceptar ya se intenta; si falta algo, devuelve qué."""
        u = mira(req)
        l = el_locke(req, u)
        if not miembro(u, l["id"]):
            raise HTTPException(403, "No estás en este locke")
        if not lim_trato.permite(u["id"]):
            raise HTTPException(429, "Vas muy rápido. Espera un momento.")
        n, d = req.path_params.get("trato"), await cuerpo(req, 4096)
        if n is None:
            d = v.dic(d, dict(con=v.rango(1, 2**53), doy=v.uid, pido=v.uid))
        elif (d := v.dic(d, dict(que=lambda x: v.texto(x, 10))))["que"] not in ("aceptar", "cancelar", "cambiar"):
            raise v.Invalido("Datos no válidos")

        def guardar():
            creados = []
            try:
                with db.tx() as c:
                    if d.get("que") != "cancelar" and not c.execute("SELECT 1 FROM lockes WHERE id=? AND intercambios", (l["id"],)).fetchone():
                        raise HTTPException(409, "En este locke no se permiten intercambios")
                    if n is None:
                        if malo := tratos.proponer(c, l["id"], u["id"], d["con"], d["doy"], d["pido"]):
                            raise HTTPException(409, malo)
                        return [], []
                    x = c.execute("SELECT * FROM intercambios WHERE id=? AND locke=? AND ? IN (de,a)", (n, l["id"], u["id"])).fetchone()
                    if not x:
                        raise HTTPException(404, "Ese intercambio no existe o no es tuyo")
                    vale = dict(cancelar=x["estado"] in ("propuesto", "aceptado"), aceptar=x["estado"] == "propuesto" and x["a"] == u["id"], cambiar=x["estado"] == "aceptado")
                    if not vale[d["que"]]:
                        raise HTTPException(409, "Ese intercambio ya no está así. Mira cómo ha quedado.")
                    if d["que"] == "cancelar":
                        c.execute("UPDATE intercambios SET estado='cancelado',momento=? WHERE id=?", (int(time.time()), n))
                        return [], []
                    c.execute("UPDATE intercambios SET estado='aceptado' WHERE id=?", (n,))
                    return tratos.hacer(c, carpeta, x, creados)
            except BaseException:
                for r in creados:
                    with contextlib.suppress(OSError):
                        os.remove(r)
                raise
        faltan, nuevos = await run_in_threadpool(guardar)
        avisar(l["id"], nuevos)
        return JSONResponse(dict(faltan=faltan))

    def jugadores(l):
        """Todos los del locke con lo último que se sabe de ellos, de más a menos fuerte. El color de cada uno no depende de ese orden."""
        jug = db.todo("SELECT u.id,u.nombre,j.estado,j.visto,r.id rom,r.gen FROM usuarios u LEFT JOIN jugadores j ON j.usuario=u.id AND j.locke=? "
                      "LEFT JOIN roms r ON r.usuario=u.id AND r.locke=? "
                      "WHERE j.locke IS NOT NULL OR u.id IN (SELECT usuario FROM miembros WHERE locke=?) ORDER BY u.nombre", l["id"], l["id"], l["id"])
        muertos = {}
        for x in db.todo("SELECT usuario,uid FROM muertes WHERE locke=? AND anulado=0", l["id"]):
            muertos.setdefault(x["usuario"], set()).add(x["uid"])
        for i, j in enumerate(jug):
            j["estado"] = json.loads(j["estado"]) if j["estado"] else None
            j["rom"], j["gen"], j["color"] = bool(l["parche"] or j["rom"]), l["gen"] if l["parche"] else j["gen"], i % 8
            j["vivos"] = vivos(j["estado"], muertos.get(j["id"], ()))
            j["sot"] = sot(j["vivos"], j["gen"])
        return sorted(jug, key=lambda j: (-(j["sot"] or 0), not j["estado"]))

    def vencer(l):
        """La inscripción se cierra a su hora la primera vez que alguien mira el locke desde entonces. Los equipos ya están guardados, así que da igual cuándo sea."""
        if db.uno("SELECT 1 FROM torneos t WHERE locke=? AND estado='abierto' AND cierra<=? AND NOT EXISTS(SELECT 1 FROM combates WHERE torneo=t.id)", l["id"], int(time.time())):
            nuevos = []
            with db.tx() as c:
                cuadro.vencer(c, l["id"], nuevos)
            avisar(l["id"], nuevos)

    def avisos(l):
        """Todos los avisos del locke, del último al primero, cada uno con lo último que dijo de él el administrador."""
        cierres = {}
        for x in db.todo("SELECT momento,tipo,datos FROM historial WHERE locke=? AND tipo IN ('repetido','revisado','descartado') ORDER BY id", l["id"]):
            d = json.loads(x["datos"])
            if "aviso" in d:
                cierres[d["aviso"]] = dict(tipo=x["tipo"], momento=x["momento"], por=d["por"], motivo=d.get("motivo"))
        return [dict(x, datos=json.loads(x["datos"]), cierre=cierres.get(x["id"])) for x in
                db.todo("SELECT id,usuario,momento,tipo,datos FROM historial WHERE locke=? AND tipo LIKE 'aviso\\_%' ESCAPE '\\' ORDER BY id DESC", l["id"])]

    async def ver_avisos(req):
        l = el_locke(req, mira(req))
        return JSONResponse([x for x in avisos(l) if x["usuario"] == req.path_params["usuario"]])

    async def torneo(req):
        """Sin número, el administrador abre la inscripción de uno. Con él, un jugador se apunta con su equipo de ahora, se borra o dice quién ganó su combate.
        El administrador también puede cambiar la fecha límite, cerrar la inscripción ya, decidir un combate o cancelar el torneo."""
        u = mira(req)
        l = el_locke(req, u)
        if not lim_trato.permite(u["id"]):
            raise HTTPException(429, "Vas muy rápido. Espera un momento.")
        n, d, nuevos = req.path_params.get("torneo"), await cuerpo(req, 4096), []
        if n is None:
            d = v.dic(d, dict(cierra=v.rango(1, 2**40)))
        else:
            campos = dict(ronda=v.rango(1, 6), hueco=v.rango(0, 31), ganador=v.rango(1, 2**53), decidir=v.booleano, cancelar=v.booleano, cerrar=v.booleano, apuntarse=v.booleano, cierra=v.rango(1, 2**40))
            d = v.dic(d, campos, tuple(campos))
            if set(d) - {"decidir"} != {"ronda", "hueco", "ganador"} and d not in ({"cancelar": True}, {"cerrar": True}) and set(d) not in ({"apuntarse"}, {"cierra"}):
                raise v.Invalido("Datos no válidos")
        if (n is None or d.get("decidir") or set(d) & {"cancelar", "cerrar", "cierra"}) and not u["admin"]:
            raise HTTPException(403, "Solo para el administrador")
        if "cierra" in d and (malo := cuadro.plazo(d["cierra"])):
            raise HTTPException(409, malo)
        vencer(l)
        with db.tx() as c:
            if n is None:
                if c.execute("SELECT 1 FROM torneos WHERE locke=? AND estado='abierto'", (l["id"],)).fetchone():
                    raise HTTPException(409, "Ya hay un torneo en marcha. Acabadlo o cancélalo antes.")
                cuadro.abrir(c, l["id"], u["id"], d["cierra"], nuevos)
            else:
                x = c.execute("SELECT * FROM torneos WHERE id=? AND locke=? AND estado<>'cancelado'", (n, l["id"])).fetchone()
                if not x:
                    raise HTTPException(404, "Ese torneo no existe")
                if x["estado"] != "abierto":
                    raise HTTPException(409, "Ese torneo ya ha acabado.")
                if "cancelar" in d:
                    cuadro.cancelar(c, x, u["id"], nuevos)
                elif "ronda" not in d:
                    if not cuadro.inscripcion(c, n):
                        raise HTTPException(409, "La inscripción ya está cerrada.")
                    if "cierra" in d:
                        c.execute("UPDATE torneos SET cierra=? WHERE id=?", (d["cierra"], n))
                        anotar(c, l["id"], u["id"], "torneo_plazo", dict(cierra=d["cierra"]), nuevos)
                    elif "cerrar" in d:
                        if not cuadro.cerrar(c, x, nuevos):
                            raise HTTPException(409, "Hacen falta al menos dos apuntados.")
                    elif not d["apuntarse"]:
                        cuadro.borrarse(c, x, u["id"], nuevos)
                    elif not miembro(u, l["id"]):
                        raise HTTPException(403, "No estás en este locke")
                    elif malo := cuadro.apuntar(c, x, next((j for j in jugadores(l) if j["id"] == u["id"]), None), nuevos):
                        raise HTTPException(409, malo)
                elif malo := cuadro.resultado(c, x, u["id"], d["ronda"], d["hueco"], d["ganador"], d.get("decidir", False), nuevos):
                    raise HTTPException(409, malo)
        avisar(l["id"], nuevos)
        return JSONResponse({})

    async def recibir(req, guardar):
        """Guarda un parche subido. `guardar(c, d)` lo apunta dentro de una transacción y devuelve los ficheros que sobran."""
        base, final = v.sha(req.headers.get("x-base")), v.sha(req.headers.get("x-final"))
        num = lambda k, lo, hi: v.ent(int(x) if (x := req.headers.get(k, "")).isascii() and x.isdigit() and len(x) < 12 else None, lo, hi)
        tam, gen = num("x-tam", 1, 512 * 2**20), num("x-gen", 0, 9) if "x-gen" in req.headers else None
        nombre = secrets.token_hex(16)
        ruta, h, n, inicio = os.path.join(carpeta, "parches", nombre), hashlib.sha256(), 0, b""
        try:
            with open(ruta, "xb") as f:
                async for t in req.stream():
                    n += len(t)
                    if n > MAX_PARCHE:
                        raise HTTPException(413, "El parche es demasiado grande")
                    if len(inicio) < len(MAGIA):
                        inicio = (inicio + t)[:len(MAGIA)]
                    h.update(t)
                    await run_in_threadpool(f.write, t)
            if inicio != MAGIA:
                raise HTTPException(400, "Eso no es un parche de Sincrolocke")
            with db.tx() as c:
                sobran = guardar(c, dict(parche=nombre, parche_sha=h.hexdigest(), base_sha=base, final_sha=final, final_tam=tam, gen=gen))
        except BaseException:
            with contextlib.suppress(OSError):
                os.remove(ruta)
            raise
        for x in sobran:
            with contextlib.suppress(OSError):
                os.remove(os.path.join(carpeta, "parches", x))

    async def parche(req):
        if req.method == "GET":
            u = cualquiera(req)
            l = el_locke(req, u)
            if not l["parche"]:
                l = db.uno("SELECT parche FROM roms WHERE locke=? AND usuario=?", l["id"], u["id"])
            if not l:
                raise HTTPException(404, "Todavía no hay ROM para ti en este locke")
            if not lim_parche.permite(u["id"]):
                raise HTTPException(429, "Demasiadas descargas. Espera un rato.")
            return FileResponse(os.path.join(carpeta, "parches", l["parche"]), media_type="application/octet-stream")
        l = el_locke(req, quien(req, admin=True))

        def guardar(c, d):
            if c.execute("SELECT 1 FROM jugadores WHERE locke=?", (l["id"],)).fetchone():
                raise HTTPException(409, "Ya hay gente jugando: la ROM no se puede cambiar")
            if c.execute("SELECT 1 FROM roms WHERE locke=?", (l["id"],)).fetchone():
                raise HTTPException(409, "En este locke cada jugador tiene su propia ROM")
            viejo = c.execute("SELECT parche FROM lockes WHERE id=?", (l["id"],)).fetchone()["parche"]
            c.execute("UPDATE lockes SET parche=:parche,parche_sha=:parche_sha,base_sha=:base_sha,final_sha=:final_sha,final_tam=:final_tam,gen=:gen WHERE id=:id", dict(d, id=l["id"]))
            return [viejo] if viejo else []
        await recibir(req, guardar)
        return JSONResponse({})

    async def roms(req):
        """Añade una ROM a un locke en el que cada jugador lleva la suya, y la reparte si a alguien le falta."""
        l = el_locke(req, quien(req, admin=True))

        def guardar(c, d):
            if c.execute("SELECT 1 FROM lockes WHERE id=? AND parche IS NOT NULL", (l["id"],)).fetchone():
                raise HTTPException(409, "En este locke todos juegan la misma ROM")
            ya = c.execute("SELECT base_sha,final_sha FROM roms WHERE locke=?", (l["id"],)).fetchall()
            if any(f["final_sha"] == d["final_sha"] for f in ya):
                return [d["parche"]]           # repetida: se queda la que había
            if ya and ya[0]["base_sha"] != d["base_sha"]:
                raise HTTPException(409, "Todas las ROM de un locke tienen que salir de la misma HeartGold original")
            if len(ya) >= MAX_ROMS:
                raise HTTPException(409, f"No caben más de {MAX_ROMS} ROM en un locke")
            c.execute("INSERT INTO roms(locke,parche,parche_sha,base_sha,final_sha,final_tam,gen) VALUES(:id,:parche,:parche_sha,:base_sha,:final_sha,:final_tam,:gen)", dict(d, id=l["id"]))
            repartir(c, l["id"])
            return []
        await recibir(req, guardar)
        avisar(l["id"], [])
        return JSONResponse({})

    def quienes(l):
        """Los del locke con su color: el mismo que les da `jugadores`, que los ordena igual."""
        q = db.todo("SELECT id,nombre FROM usuarios WHERE id IN (SELECT usuario FROM jugadores WHERE locke=?1 UNION SELECT usuario FROM miembros WHERE locke=?1) ORDER BY nombre", l["id"])
        return [dict(x, color=i % 8) for i, x in enumerate(q)]

    def mensajes(l):
        return db.todo("SELECT m.id,m.usuario,u.nombre,m.momento,m.texto FROM mensajes m JOIN usuarios u ON u.id=m.usuario WHERE m.locke=? ORDER BY m.id DESC LIMIT 100", l["id"])[::-1]

    async def ver(req):
        u = mira(req)
        l = el_locke(req, u)
        ahora = int(time.time())
        vencer(l)
        jug, todos = jugadores(l), avisos(l)
        for j in jug:
            suyos = [x["cierre"] and x["cierre"]["tipo"] for x in todos if x["usuario"] == j["id"]]
            # `total` es el histórico: los revisados siguen contando, los que eran un error no
            j["avisos"] = dict(nuevos=suyos.count(None), total=suyos.count(None) + suyos.count("revisado"))
            j["fuerza"] = [dict(uid=m["uid"], total=sum(estadisticas(m, j["gen"]))) for m in j.pop("vivos")]
            j["conectado"] = bool(j["visto"] and ahora - j["visto"] < 45)
            j["en_directo"] = bool(pantallas.viva(l["id"], j["id"]))
        his = db.todo("SELECT id,usuario,momento,tipo,datos FROM historial WHERE locke=? ORDER BY id DESC LIMIT 150", l["id"])
        for x in his:
            x["datos"] = json.loads(x["datos"])
        return JSONResponse(dict(
            yo=u["id"], locke=dict({k: l[k] for k in ("id", "nombre", "desde_bolas", "creado", "intercambios")}, comun=bool(l["parche"]), roms=db.uno("SELECT count(*) n FROM roms WHERE locke=?", l["id"])["n"]), jugadores=jug, historial=his, torneos=cuadro.lista(db, l["id"], u["id"]),
            mensajes=mensajes(l),
            intercambios=[dict(x, doy=json.loads(x["doy"]), pido=json.loads(x["pido"])) for x in db.todo(
                "SELECT id,de,a,doy,pido,estado,momento FROM intercambios WHERE locke=? AND estado<>'cancelado' ORDER BY estado='hecho', id DESC LIMIT 60", l["id"])],
            encuentros=db.todo("SELECT id,usuario,lugar,uid,especie,nivel,shiny,momento,capturado,repetido FROM encuentros WHERE locke=? AND anulado=0 ORDER BY id", l["id"]),
            saltados=db.todo("SELECT usuario,lugar,especie,repetido FROM encuentros WHERE locke=? AND anulado=2 ORDER BY id", l["id"]),
            eventos=db.todo("SELECT usuario,lugar,uid,especie,nivel,shiny,capturado FROM encuentros WHERE locke=? AND anulado=3 ORDER BY id", l["id"]),
            huevos=db.todo("SELECT usuario,uid,especie,shiny,lugar,origen FROM huevos WHERE locke=? ORDER BY rowid", l["id"]),
            devolver=[f["usuario"] for f in db.todo("SELECT usuario FROM jugadores WHERE locke=? AND devolver IS NOT NULL", l["id"])],
            muertes=db.todo("SELECT id,usuario,uid,especie,mote,nivel,lugar,rival,momento FROM muertes WHERE locke=? AND anulado=0 ORDER BY id", l["id"])))

    async def cajas(req):
        l = el_locke(req, mira(req))
        f = db.uno("SELECT cajas FROM jugadores WHERE locke=? AND usuario=?", l["id"], req.path_params["usuario"])
        return Response((f and f["cajas"]) or "[]", media_type="application/json")

    async def aprende(req):
        """El administrador guarda lo que aprende cada especie en una ROM del locke; cualquiera de dentro mira lo de un Pokémon de un jugador, o qué hacen ahí ataques y habilidades."""
        if req.method == "POST":
            l = el_locke(req, quien(req, admin=True))
            d = saber.datos(await cuerpo(req, saber.MAXIMO))
            with db.tx() as c:
                if not c.execute("SELECT 1 FROM lockes WHERE id=?1 AND final_sha=?2 UNION SELECT 1 FROM roms WHERE locke=?1 AND final_sha=?2", (l["id"], d["final_sha"])).fetchone():
                    raise HTTPException(404, "Esa ROM no es de este locke")
                saber.guardar(c, d)
            return JSONResponse({})
        l, p = el_locke(req, mira(req)), req.path_params
        rom = l if l["final_sha"] else db.uno("SELECT final_sha,gen FROM roms WHERE locke=? AND usuario=?", l["id"], p["usuario"])
        f = rom and db.uno("SELECT datos FROM aprende WHERE final_sha=?", rom["final_sha"])
        d = f and json.loads(f["datos"])
        if "uid" not in p:
            return JSONResponse(dict(ataques=d["ataques"], habilidades=d["habilidades"]) if d else dict(ataques=[], habilidades=[]))
        j = db.uno("SELECT estado,cajas FROM jugadores WHERE locke=? AND usuario=?", l["id"], p["usuario"])
        equipo, cajas = (json.loads(j["estado"] or "{}").get("equipo", []), json.loads(j["cajas"] or "[]")) if j else ([], [])
        m = next((m for m in [*equipo, *(m for c in cajas for m in c["mons"])] if m["uid"] == p["uid"] and not m["huevo"]), None)
        if not m:                                       # el nivel lo pone el servidor: con uno inventado se verían los que faltan
            raise HTTPException(404, "Ese Pokémon ya no está ahí")
        # Con las estadísticas base al azar (gen 0) no se sabe cuánto tiene: mejor no decir nada que decirlo mal.
        e = estadisticas(m, rom["gen"]) if rom and rom["gen"] else None
        if e and "ps_max" in m:                         # los del equipo traen los suyos del juego
            e[0] = m["ps_max"]
        return JSONResponse(dict(familia=saber.familia(d, m["especie"], m["forma"], m["nivel"]) if d else [], estadisticas=e))

    async def miembros(req):
        """El administrador decide, entre todas las cuentas, quién está en el locke. Sacar a alguien no borra lo que ya hizo."""
        l = el_locke(req, quien(req, admin=True))
        if req.method == "GET":
            return JSONResponse(dict(
                comun=bool(l["parche"]), publico=bool(l["publico"]), libres=db.uno("SELECT count(*) n FROM roms WHERE locke=? AND usuario IS NULL", l["id"])["n"],
                cuentas=db.todo("SELECT id,nombre,EXISTS(SELECT 1 FROM miembros WHERE locke=? AND usuario=usuarios.id) dentro,"
                                "EXISTS(SELECT 1 FROM roms WHERE locke=? AND usuario=usuarios.id) rom FROM usuarios ORDER BY nombre", l["id"], l["id"])))
        d = v.dic(await cuerpo(req, 4096), dict(usuario=v.rango(1, 2**53), dentro=v.booleano))
        with db.tx() as c:
            if not c.execute("SELECT 1 FROM usuarios WHERE id=?", (d["usuario"],)).fetchone():
                raise HTTPException(404, "Esa cuenta no existe")
            c.execute("INSERT OR IGNORE INTO miembros VALUES(?,?)" if d["dentro"] else "DELETE FROM miembros WHERE locke=? AND usuario=?", (l["id"], d["usuario"]))
            c.execute("DELETE FROM vetados WHERE locke=? AND usuario=?" if d["dentro"] else "INSERT OR IGNORE INTO vetados VALUES(?,?)", (l["id"], d["usuario"]))
            if not d["dentro"]:                # si no llegó a jugar, su ROM queda libre para otro
                c.execute("UPDATE roms SET usuario=NULL WHERE locke=? AND usuario=? AND usuario NOT IN (SELECT usuario FROM jugadores WHERE locke=?)", (l["id"], d["usuario"], l["id"]))
            repartir(c, l["id"])
        avisar(l["id"], [])
        return JSONResponse({})

    async def anular(req):
        """El administrador puede anular un encuentro o una muerte (un fallo, una partida de prueba...). Queda escrito."""
        a = quien(req, admin=True)
        l = el_locke(req, a)
        d = v.dic(await cuerpo(req, 4096), dict(tipo=lambda x: x, id=v.rango(1, 2**53), motivo=lambda x: v.texto(x, 200, 3)))
        tabla = {"encuentro": "encuentros", "muerte": "muertes"}.get(d["tipo"] if type(d["tipo"]) is str else "")
        if not tabla:
            raise v.Invalido("tipo no válido")
        nuevos = []
        with db.tx() as c:
            f = c.execute(f"SELECT usuario,especie,lugar FROM {tabla} WHERE id=? AND locke=? AND anulado=0", (d["id"], l["id"])).fetchone()
            if not f:
                raise HTTPException(404, "No existe o ya estaba anulado")
            c.execute(f"UPDATE {tabla} SET anulado=1 WHERE id=?", (d["id"],))
            anotar(c, l["id"], f["usuario"], "anulado", dict(que=d["tipo"], especie=f["especie"], lugar=f["lugar"], por=a["nombre"], motivo=d["motivo"]), nuevos)
        avisar(l["id"], nuevos)
        return JSONResponse({})

    async def devolver(req):
        """El administrador le devuelve a alguien el Pokémon de evento de la Ruta 36, para que vuelva a intentarlo. Lo hace su app cuando anda; entonces queda escrito."""
        a = quien(req, admin=True)
        l = el_locke(req, a)
        d = v.dic(await cuerpo(req, 4096), dict(usuario=v.rango(1, 2**53), dar=v.booleano))
        with db.tx() as c:
            if d["dar"] and c.execute("SELECT 1 FROM encuentros WHERE locke=? AND usuario=? AND lugar=? AND anulado=3 AND capturado=1", (l["id"], d["usuario"], ARBOL)).fetchone():
                raise HTTPException(409, "Ya lo ha capturado.")
            if not c.execute("UPDATE jugadores SET devolver=? WHERE locke=? AND usuario=? AND estado IS NOT NULL", (a["nombre"] if d["dar"] else None, l["id"], d["usuario"])).rowcount:
                raise HTTPException(404, "Aún no ha empezado su partida.")
        avisar(l["id"], [])
        return JSONResponse({})

    async def repetido(req):
        """El administrador aclara que un aviso de segunda captura venía de saltarse un repetido. El servidor comprueba que ya lo tenía."""
        a = quien(req, admin=True)
        l = el_locke(req, a)
        d = v.dic(await cuerpo(req, 4096), dict(aviso=v.rango(1, 2**53)))
        with db.tx() as c:
            f = c.execute("SELECT * FROM historial WHERE id=? AND locke=? AND tipo='aviso_captura_extra'", (d["aviso"], l["id"])).fetchone()
            if not f:
                raise HTTPException(404, "Ese aviso no existe")
            r = era_repetido(c, l["id"], f, a["nombre"], LINEAS)
            if type(r) is str:
                raise HTTPException(409, r)
        avisar(l["id"], r)
        return JSONResponse({})

    async def revisar(req):
        """El administrador da por revisado un aviso, que pasa a contar solo en el histórico, o dice que era un error y no cuenta en ninguno. El aviso y el motivo quedan siempre en el historial."""
        a = quien(req, admin=True)
        l = el_locke(req, a)
        d = v.dic(await cuerpo(req, 4096), dict(aviso=v.rango(1, 2**53), motivo=lambda x: v.texto(x, 200, 3), error=v.booleano), ("error",))
        nuevos, error = [], d.get("error", False)
        with db.tx() as c:
            f = c.execute("SELECT usuario FROM historial WHERE id=? AND locke=? AND tipo LIKE 'aviso\\_%' ESCAPE '\\'", (d["aviso"], l["id"])).fetchone()
            if not f:
                raise HTTPException(404, "Ese aviso no existe")
            ya = {x["tipo"] for x in c.execute("SELECT tipo FROM historial WHERE locke=? AND tipo IN ('repetido','revisado','descartado') AND json_extract(datos,'$.aviso')=?", (l["id"], d["aviso"]))}
            if ya - ({"revisado"} if error else set()):
                raise HTTPException(409, "Ese aviso ya estaba aclarado.")
            anotar(c, l["id"], f["usuario"], "descartado" if error else "revisado", dict(aviso=d["aviso"], por=a["nombre"], motivo=d["motivo"]), nuevos)
        avisar(l["id"], nuevos)
        return JSONResponse({})

    async def chat(req):
        """Con GET, los mensajes y lo justo para pintarlos. Con `texto`, escribe. Con `borrar`, quita un mensaje: cada uno los suyos, y el administrador, todos."""
        u = mira(req)
        l = el_locke(req, u)
        if req.method != "POST":
            return JSONResponse(dict(yo=u["id"], jugadores=quienes(l), mensajes=mensajes(l)))
        d = v.dic(await cuerpo(req, 4096), dict(texto=lambda x: v.texto(x, 400).strip(), borrar=v.rango(1, 2**53)), ("texto", "borrar"))
        if len(d) != 1 or d.get("texto") == "":
            raise v.Invalido("Escribe algo.")
        if not lim_chat.permite(u["id"]):
            raise HTTPException(429, "Vas muy rápido. Espera un momento.")
        with db.tx() as c:
            if "texto" in d:
                c.execute("INSERT INTO mensajes(locke,usuario,momento,texto) VALUES(?,?,?,?)", (l["id"], u["id"], int(time.time()), d["texto"]))
                c.execute("DELETE FROM mensajes WHERE locke=? AND id<=(SELECT id FROM mensajes WHERE locke=? ORDER BY id DESC LIMIT 1 OFFSET ?)", (l["id"], l["id"], MAX_MENSAJES))
            elif not c.execute("DELETE FROM mensajes WHERE id=? AND locke=? AND (usuario=? OR ?)", (d["borrar"], l["id"], u["id"], u["admin"])).rowcount:
                raise HTTPException(404, "Ese mensaje no existe o no es tuyo")
        avisar(l["id"], [])
        return JSONResponse({})

    async def directo(req):
        u = quien(req)
        l = el_locke(req, u)
        colas = oyentes.setdefault(l["id"], {})
        if sum(x == u["id"] for x in colas.values()) >= 6:
            raise HTTPException(429, "Demasiadas pestañas abiertas")
        token = req.cookies.get(COOKIE)

        def sigue():                              # por si ha cerrado sesión o le han sacado del locke
            x = buscar(token, "web")
            return x and (x["admin"] or miembro(x, l["id"]))

        async def emitir():
            cola = asyncio.Queue(100)
            colas[cola] = u["id"]              # aquí dentro, para que siempre se quite al cortar
            try:
                yield "retry: 3000\n\n"
                while True:
                    try:
                        n = await asyncio.wait_for(cola.get(), 20)
                        if not sigue():
                            return
                        yield f"data: {json.dumps(n, ensure_ascii=False)}\n\n"
                    except asyncio.TimeoutError:
                        if not sigue():
                            return
                        yield ": sigo aquí\n\n"
            finally:
                colas.pop(cola, None)
        return StreamingResponse(emitir(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    # --- la app para jugar ---
    async def datos(req):
        u = quien_cliente(req)
        l = el_locke(req, u)
        if not miembro(u, l["id"]):
            raise HTTPException(403, "No estás en este locke")
        if not lim_datos.permite(u["id"]):
            raise HTTPException(429, "Demasiados envíos")
        d = v.envio(await cuerpo(req, 2 * 2**20))
        turno = d.pop("turno", None)

        def guardar():
            with db.tx() as c:
                if turno:
                    es_su_turno(c, l["id"], u["id"], turno)
                nuevos = aplicar(c, l, u["id"], d, MAPAS, LINEAS, TOPES)
                return nuevos, recordar(c, l, u["id"], d, MAPAS, SALVAJES)
        nuevos, dice = await run_in_threadpool(guardar)
        if nuevos or "estado" in d or "cajas" in d:
            avisar(l["id"], nuevos)
        # La app dice hasta qué mensaje ha leído y se le contesta cuántos hay nuevos de los demás
        leido = req.query_params.get("leido", "")
        if not (leido.isascii() and leido.isdigit() and len(leido) < 16):
            return JSONResponse(dice)
        # ... y los que le mencionan, para enseñárselos encima del juego
        con_arroba = db.todo("SELECT m.id,u.nombre,m.texto FROM mensajes m JOIN usuarios u ON u.id=m.usuario WHERE m.locke=? AND m.id>? AND m.usuario<>? AND m.texto LIKE '%@%' ORDER BY m.id DESC LIMIT 20", l["id"], int(leido), u["id"])
        dice["menciones"] = [x for x in reversed(con_arroba) if menciona(x["texto"], u["nombre"])][-5:]
        return JSONResponse(dict(dice, **db.uno("SELECT (SELECT COALESCE(max(id),0) FROM mensajes WHERE locke=?1) ultimo,(SELECT count(*) FROM mensajes WHERE locke=?1 AND id>?2 AND usuario<>?3) nuevos", l["id"], int(leido), u["id"])))

    # Las partidas son privadas: cada uno solo llega a la suya. El servidor no las abre, solo las guarda.
    def jugador(req):
        u = quien_cliente(req)
        l = el_locke(req, u)
        if not miembro(u, l["id"]):
            raise HTTPException(403, "No estás en este locke")
        return u["id"], l["id"]

    def es_su_turno(c, locke, usuario, turno):
        f = c.execute("SELECT turno FROM turnos WHERE locke=? AND usuario=?", (locke, usuario)).fetchone()
        if not f or not secrets.compare_digest(f["turno"], turno):
            raise HTTPException(409, "Has abierto esta partida en otro sitio")

    async def abrir_partida(req):
        """Qué hay guardado. Con POST, además, el dispositivo se queda el turno: solo él puede escribir."""
        u, l = jugador(req)
        r = {}
        if req.method == "POST":
            r["turno"] = secrets.token_hex(16)
            with db.tx() as c:
                c.execute("INSERT INTO turnos(locke,usuario,turno) VALUES(?,?,?) ON CONFLICT(locke,usuario) DO UPDATE SET turno=excluded.turno", (l, u, r["turno"]))
        t = db.uno("SELECT version FROM turnos WHERE locke=? AND usuario=?", l, u)
        return JSONResponse(dict(r, version=t["version"] if t else 0, partidas={
            f.pop("tipo"): f for f in db.todo("SELECT tipo,tam,version,tiempo,momento FROM partidas WHERE locke=? AND usuario=? AND tipo<>'melonds'", l, u)}))

    async def partida(req):
        u, l = jugador(req)
        tipo = req.path_params["tipo"]
        if tipo not in ("sav", "web"):
            raise HTTPException(404, "No existe")
        if not lim_partida.permite(u):
            raise HTTPException(429, "Demasiadas copias seguidas. Espera un poco.")
        if req.method == "GET":
            f = db.uno("SELECT fichero FROM partidas WHERE locke=? AND usuario=? AND tipo=?", l, u, tipo)
            if not f:
                raise HTTPException(404, "No hay partida guardada")
            return FileResponse(os.path.join(carpeta, "partidas", f["fichero"]), media_type="application/octet-stream")
        turno, t = v.turno(req.headers.get("x-turno")), req.headers.get("x-tiempo", "")
        tiempo = v.ent(int(t), 0, 1000 * 3600) if t.isascii() and t.isdigit() and len(t) < 9 else None
        with db.tx() as c:                        # antes de recibir nada
            es_su_turno(c, l, u, turno)
        d = bytearray()
        async for x in req.stream():
            d += x
            if len(d) > (SAV if tipo == "sav" else MAX_PARTIDA):
                raise HTTPException(413, "La partida es demasiado grande")
        if not d or (tipo == "sav" and len(d) != SAV):
            raise HTTPException(400, "Eso no es una partida")
        nombre = secrets.token_hex(16)
        ruta = os.path.join(carpeta, "partidas", nombre)

        def guardar():
            try:
                with open(ruta, "xb") as f:
                    f.write(d)
                    f.flush()
                    os.fsync(f.fileno())
                with db.tx() as c:
                    es_su_turno(c, l, u, turno)
                    viejo = c.execute("SELECT fichero FROM partidas WHERE locke=? AND usuario=? AND tipo=?", (l, u, tipo)).fetchone()
                    n = c.execute("UPDATE turnos SET version=version+1 WHERE locke=? AND usuario=? RETURNING version", (l, u)).fetchone()["version"]
                    c.execute("INSERT OR REPLACE INTO partidas VALUES(?,?,?,?,?,?,?,?)", (l, u, tipo, nombre, len(d), n, tiempo, int(time.time())))
            except BaseException:
                with contextlib.suppress(OSError):
                    os.remove(ruta)
                raise
            if viejo:
                with contextlib.suppress(OSError):
                    os.remove(os.path.join(carpeta, "partidas", viejo["fichero"]))
            return n
        return JSONResponse(dict(version=await run_in_threadpool(guardar)))

    async def pantalla(req):
        """El jugador: POST para esperar a que alguien mire, y PUT con cada imagen mientras le miran. No se guarda ninguna."""
        u, n = jugador(req)
        poner = req.method == "PUT"
        if not (lim_pantalla if poner else lim_espera).permite(u):
            raise HTTPException(429, "Demasiadas imágenes seguidas")
        d = bytearray()
        async for t in req.stream():
            d += t
            if len(d) > MAX_IMAGEN:
                raise HTTPException(413, "Imagen demasiado grande")
        if poner and not (req.headers.get("content-type") == "image/jpeg" and d[:3] == b"\xff\xd8\xff" and d[-2:] == b"\xff\xd9"):
            raise HTTPException(400, "Eso no es una imagen")
        p, nueva = pantallas.juega(n, u)
        if nueva:
            avisar(n, [])
        if poner and p.miran():
            p.imagen, p.pausa, p.n = bytes(d), req.query_params.get("pausa") == "1", p.n + 1
            p.avisa()
        elif not p.miran():
            p.imagen = None
            if not poner:
                await p.hasta(p.miran, ESPERA_JUGADOR)
        p.visto = time.monotonic()
        return JSONResponse(dict(mirando=p.miran()))

    async def mirar(req):
        """Los del locke: la siguiente imagen después de la número `tras`. Delante van su número (4 bytes) y si está en pausa (1)."""
        u = mira(req)
        l = el_locke(req, u)
        if not lim_mirar.permite(u["id"]):
            raise HTTPException(429, "Demasiadas peticiones seguidas")
        try:
            tras = int(req.query_params.get("tras", "0")[:12])
        except ValueError:
            raise HTTPException(400, "Datos no válidos")
        p = pantallas.viva(l["id"], req.path_params["usuario"])
        if not p:
            raise HTTPException(404, "Ahora no está jugando")
        if not pantallas.mira(p, u):
            raise HTTPException(429, "Ya hay demasiada gente mirando. Prueba dentro de un rato.")
        await p.hasta(lambda: p.imagen and p.n != tras, ESPERA_MIRON)
        if not p.imagen or p.n == tras:
            return Response(status_code=204)
        return Response(p.n.to_bytes(4, "big") + bytes([p.pausa]) + p.imagen, media_type="application/octet-stream")

    async def portada(req):
        return FileResponse(os.path.join(WEB, "index.html"))

    async def jugar(req):
        return FileResponse(os.path.join(WEB, "jugar", "index.html"))

    async def a_jugar(req):
        return RedirectResponse("/jugar/", 308)

    async def error_http(req, e):
        return JSONResponse(dict(error=e.detail), e.status_code)

    async def error_datos(req, e):
        return JSONResponse(dict(error=str(e)), 400)

    async def cortado(req, e):
        return Response(status_code=400)

    async def error_interno(req, e):
        log.exception("Error interno en %s", req.url.path)
        return JSONResponse(dict(error="Error interno del servidor"), 500)

    L = "/api/lockes/{id:int}"
    app = Starlette(routes=[
        Route("/", portada), Route("/jugar", a_jugar), Route("/jugar/", jugar),
        Route("/api/entrar", entrar, methods=["POST"]), Route("/api/registro", registro, methods=["POST"]),
        Route("/api/salir", salir, methods=["POST"]), Route("/api/yo", yo),
        Route("/api/publicos", publicos), Route(L + "/unirse", unirse, methods=["POST"]), Route(L + "/publico", publico, methods=["POST"]), Route(L + "/intercambios", permitir, methods=["POST"]),
        Route(L + "/intercambio", intercambio, methods=["POST"]), Route(L + "/intercambio/{trato:int}", intercambio, methods=["POST"]),
        Route("/api/lockes", lockes, methods=["GET", "POST"]), Route(L, ver), Route(L + "/parche", parche, methods=["GET", "PUT"]), Route(L + "/roms", roms, methods=["POST"]),
        Route(L + "/aprende", aprende, methods=["POST"]), Route(L + "/aprende/{usuario:int}", aprende), Route(L + "/aprende/{usuario:int}/{uid}", aprende),
        Route(L + "/torneo", torneo, methods=["POST"]), Route(L + "/torneo/{torneo:int}", torneo, methods=["POST"]),
        Route(L + "/directo", directo), Route(L + "/miembros", miembros, methods=["GET", "POST"]), Route(L + "/cajas/{usuario:int}", cajas), Route(L + "/pantalla/{usuario:int}", mirar), Route(L + "/anular", anular, methods=["POST"]), Route(L + "/avisos/{usuario:int}", ver_avisos), Route(L + "/repetido", repetido, methods=["POST"]), Route(L + "/evento", devolver, methods=["POST"]), Route(L + "/revisar", revisar, methods=["POST"]), Route(L + "/chat", chat, methods=["GET", "POST"]),
        Route("/api/cliente/entrar", entrar_cliente, methods=["POST"]), Route("/api/cliente/pase", pase, methods=["POST"]), Route("/api/cliente" + L[4:] + "/datos", datos, methods=["POST"]),
        Route("/api/cliente" + L[4:] + "/pantalla", pantalla, methods=["POST", "PUT"]),
        Route("/api/cliente" + L[4:] + "/partida", abrir_partida, methods=["GET", "POST"]), Route("/api/cliente" + L[4:] + "/partida/{tipo}", partida, methods=["GET", "PUT"]),
        Mount("/", StaticFiles(directory=WEB)),
    ], exception_handlers={HTTPException: error_http, v.Invalido: error_datos, ClientDisconnect: cortado, Exception: error_interno})
    app.state.db = db
    return Seguro(app, {h.strip().lower() for h in hosts if h.strip()})


def app():
    """Fábrica para uvicorn: uvicorn --factory servidor.app:app"""
    os.umask(0o077)
    return crear_app(os.environ.get("SINCROLOCKE_DATOS", "datos"), os.environ.get("SINCROLOCKE_HOSTS", "").split(","))

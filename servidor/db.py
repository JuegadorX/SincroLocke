"""SQLite. El historial es de solo añadir: lo imponen disparadores de la propia base de datos."""
import json, os, sqlite3, threading
from contextlib import contextmanager, suppress

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios(
  id INTEGER PRIMARY KEY, nombre TEXT NOT NULL UNIQUE COLLATE NOCASE, clave TEXT NOT NULL,
  admin INTEGER NOT NULL DEFAULT 0, creado INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sesiones(
  huella TEXT PRIMARY KEY, usuario INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  tipo TEXT NOT NULL CHECK(tipo IN('web','cliente')), caduca INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS lockes(
  id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, desde_bolas INTEGER NOT NULL DEFAULT 1, creado INTEGER NOT NULL,
  parche TEXT, parche_sha TEXT, base_sha TEXT, final_sha TEXT, final_tam INTEGER, gen INTEGER,
  publico INTEGER NOT NULL DEFAULT 0, intercambios INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS jugadores(
  locke INTEGER NOT NULL REFERENCES lockes(id), usuario INTEGER NOT NULL REFERENCES usuarios(id),
  entrenador INTEGER, tiempo INTEGER, estado TEXT, cajas TEXT, visto INTEGER, regalos TEXT,     -- regalos: lo que le ha dado la app
  devolver TEXT,                                -- quién ha pedido que le vuelva a salir el Pokémon de evento de la Ruta 36, hasta que la app lo hace
  PRIMARY KEY(locke, usuario));
CREATE TABLE IF NOT EXISTS miembros(
  locke INTEGER NOT NULL REFERENCES lockes(id), usuario INTEGER NOT NULL REFERENCES usuarios(id),
  PRIMARY KEY(locke, usuario));
CREATE TABLE IF NOT EXISTS vetados(           -- a quien saca el administrador: no puede volver por su cuenta a un locke público
  locke INTEGER NOT NULL REFERENCES lockes(id), usuario INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  PRIMARY KEY(locke, usuario));
CREATE TABLE IF NOT EXISTS borrados(locke INTEGER PRIMARY KEY);   -- su número no se reutiliza: los jugadores aún tienen esa carpeta
CREATE TABLE IF NOT EXISTS roms(              -- lockes con una ROM distinta por jugador; usuario vacío = sin repartir
  id INTEGER PRIMARY KEY, locke INTEGER NOT NULL REFERENCES lockes(id), usuario INTEGER REFERENCES usuarios(id),
  parche TEXT NOT NULL, parche_sha TEXT NOT NULL, base_sha TEXT NOT NULL, final_sha TEXT NOT NULL, final_tam INTEGER NOT NULL, gen INTEGER,
  UNIQUE(locke, final_sha), UNIQUE(locke, usuario));
CREATE TABLE IF NOT EXISTS roms_antes(        -- las que se han cambiado por otra compatible: sus autoguardados siguen valiendo
  locke INTEGER NOT NULL REFERENCES lockes(id), final_sha TEXT NOT NULL, nueva_sha TEXT NOT NULL,
  parche TEXT NOT NULL, parche_sha TEXT NOT NULL, final_tam INTEGER NOT NULL, momento INTEGER NOT NULL, PRIMARY KEY(locke, final_sha));
CREATE TABLE IF NOT EXISTS intercambios(      -- `de` ofrece `doy` y quiere `pido`, que es de `a`
  id INTEGER PRIMARY KEY AUTOINCREMENT, locke INTEGER NOT NULL REFERENCES lockes(id), de INTEGER NOT NULL REFERENCES usuarios(id), a INTEGER NOT NULL REFERENCES usuarios(id),
  doy TEXT NOT NULL, pido TEXT NOT NULL, estado TEXT NOT NULL CHECK(estado IN('propuesto','aceptado','hecho','cancelado')), creado INTEGER NOT NULL, momento INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS intercambios_locke ON intercambios(locke, id);
CREATE TABLE IF NOT EXISTS copias(            -- partidas de justo antes de cada intercambio, por si hubiera que volver
  intercambio INTEGER NOT NULL REFERENCES intercambios(id), usuario INTEGER NOT NULL REFERENCES usuarios(id), fichero TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS torneos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, locke INTEGER NOT NULL REFERENCES lockes(id), por INTEGER NOT NULL REFERENCES usuarios(id), creado INTEGER NOT NULL,
  momento INTEGER NOT NULL, estado TEXT NOT NULL CHECK(estado IN('abierto','acabado','cancelado')), ganador INTEGER REFERENCES usuarios(id),
  cierra INTEGER);                            -- hasta cuándo se puede uno apuntar; sin combates, la inscripción sigue abierta
CREATE UNIQUE INDEX IF NOT EXISTS un_torneo_abierto ON torneos(locke) WHERE estado='abierto';
CREATE TABLE IF NOT EXISTS inscritos(         -- con el equipo y la fuerza que tenía cada uno al apuntarse; `puesto` es 0 hasta que se hace el cuadro
  torneo INTEGER NOT NULL REFERENCES torneos(id), usuario INTEGER NOT NULL REFERENCES usuarios(id), puesto INTEGER NOT NULL, sot INTEGER NOT NULL,
  equipo TEXT NOT NULL, PRIMARY KEY(torneo, usuario));
CREATE TABLE IF NOT EXISTS combates(          -- `dice_a` y `dice_b`: quién ganó según cada uno; `decidido`: lo zanjó el administrador
  torneo INTEGER NOT NULL REFERENCES torneos(id), ronda INTEGER NOT NULL, hueco INTEGER NOT NULL, a INTEGER, b INTEGER,
  dice_a INTEGER, dice_b INTEGER, ganador INTEGER, decidido INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(torneo, ronda, hueco));
CREATE TABLE IF NOT EXISTS aprende(final_sha TEXT PRIMARY KEY, datos TEXT NOT NULL);   -- movimientos por nivel y evoluciones de cada ROM
CREATE TABLE IF NOT EXISTS partidas(          -- copia de cada partida, para seguirla en otro dispositivo; `version` crece con cada subida
  locke INTEGER NOT NULL REFERENCES lockes(id), usuario INTEGER NOT NULL REFERENCES usuarios(id), tipo TEXT NOT NULL CHECK(tipo IN('sav','web','melonds')),    -- 'melonds': de cuando había lanzador; ya no se usa
  fichero TEXT NOT NULL, tam INTEGER NOT NULL, version INTEGER NOT NULL, tiempo INTEGER, momento INTEGER NOT NULL,
  PRIMARY KEY(locke, usuario, tipo));
CREATE TABLE IF NOT EXISTS turnos(            -- en qué dispositivo está abierta: solo el último que la abre puede escribir
  locke INTEGER NOT NULL REFERENCES lockes(id), usuario INTEGER NOT NULL REFERENCES usuarios(id),
  turno TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(locke, usuario));
CREATE TABLE IF NOT EXISTS encuentros(
  id INTEGER PRIMARY KEY, locke INTEGER NOT NULL, usuario INTEGER NOT NULL, lugar INTEGER NOT NULL,
  uid TEXT NOT NULL, especie INTEGER NOT NULL, nivel INTEGER NOT NULL, shiny INTEGER NOT NULL,
  momento INTEGER NOT NULL, capturado INTEGER NOT NULL DEFAULT 0,
  anulado INTEGER NOT NULL DEFAULT 0,         -- 1: lo ha anulado el administrador; 2: era un repetido y se lo ha saltado; 3: es de evento y va aparte
  repetido INTEGER);                          -- especie de su misma línea evolutiva que ya tenía
CREATE UNIQUE INDEX IF NOT EXISTS un_encuentro_por_ruta ON encuentros(locke, usuario, lugar) WHERE anulado=0;
CREATE TABLE IF NOT EXISTS huevos(            -- lo que ha salido de cada huevo; sigue aquí aunque evolucione, se intercambie o se libere
  locke INTEGER NOT NULL REFERENCES lockes(id), usuario INTEGER NOT NULL REFERENCES usuarios(id), uid TEXT NOT NULL,
  especie INTEGER NOT NULL, shiny INTEGER NOT NULL,
  lugar INTEGER NOT NULL,                     -- dónde se abrió
  origen INTEGER,                             -- quién le dio el huevo, como lo apunta el juego; nulo hasta que lo manda la app
  PRIMARY KEY(locke, uid));
CREATE TABLE IF NOT EXISTS muertes(
  id INTEGER PRIMARY KEY, locke INTEGER NOT NULL, usuario INTEGER NOT NULL, uid TEXT NOT NULL,
  especie INTEGER NOT NULL, mote TEXT NOT NULL, nivel INTEGER NOT NULL, lugar INTEGER NOT NULL,
  rival INTEGER, momento INTEGER NOT NULL, anulado INTEGER NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS una_muerte ON muertes(locke, usuario, uid) WHERE anulado=0;
CREATE TABLE IF NOT EXISTS mensajes(          -- el chat de cada locke
  id INTEGER PRIMARY KEY AUTOINCREMENT, locke INTEGER NOT NULL REFERENCES lockes(id), usuario INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  momento INTEGER NOT NULL, texto TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS mensajes_locke ON mensajes(locke, id);
CREATE TABLE IF NOT EXISTS historial(
  id INTEGER PRIMARY KEY AUTOINCREMENT, locke INTEGER NOT NULL, usuario INTEGER NOT NULL,
  momento INTEGER NOT NULL, tipo TEXT NOT NULL, datos TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS historial_locke ON historial(locke, id);

CREATE TRIGGER IF NOT EXISTS historial_no_cambia BEFORE UPDATE ON historial
  BEGIN SELECT RAISE(ABORT,'el historial no se modifica'); END;
CREATE TRIGGER IF NOT EXISTS historial_no_borra BEFORE DELETE ON historial
  BEGIN SELECT RAISE(ABORT,'el historial no se borra'); END;
CREATE TRIGGER IF NOT EXISTS muertes_no_borra BEFORE DELETE ON muertes
  BEGIN SELECT RAISE(ABORT,'las muertes no se borran'); END;
CREATE TRIGGER IF NOT EXISTS muertes_no_cambia BEFORE UPDATE OF locke,usuario,uid,especie,mote,nivel,lugar,rival,momento ON muertes
  BEGIN SELECT RAISE(ABORT,'las muertes no se modifican'); END;
CREATE TRIGGER IF NOT EXISTS encuentros_no_borra BEFORE DELETE ON encuentros
  BEGIN SELECT RAISE(ABORT,'los encuentros no se borran'); END;
CREATE TRIGGER IF NOT EXISTS encuentros_no_cambia BEFORE UPDATE OF locke,usuario,lugar,uid,especie,nivel,shiny,momento ON encuentros
  BEGIN SELECT RAISE(ABORT,'los encuentros no se modifican'); END;
"""


class Base:
    def __init__(self, carpeta):
        for x in ("parches", "partidas"):
            os.makedirs(os.path.join(carpeta, x), mode=0o700, exist_ok=True)
        self.carpeta = carpeta
        self.con = sqlite3.connect(os.path.join(carpeta, "sincrolocke.db"), check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        self.cerrojo = threading.RLock()
        self.con.executescript("PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;")
        antigua = not self.uno("SELECT 1 FROM sqlite_master WHERE name='miembros'")
        sin_huevos = not self.uno("SELECT 1 FROM sqlite_master WHERE name='huevos'")
        self.con.executescript(ESQUEMA)
        with self.tx() as c:
            if antigua:                        # de cuando no había miembros: siguen dentro los que ya jugaban y el administrador
                c.execute("INSERT OR IGNORE INTO miembros SELECT locke,usuario FROM jugadores")
                c.execute("INSERT OR IGNORE INTO miembros SELECT l.id,u.id FROM lockes l, usuarios u WHERE u.admin=1")
            if sin_huevos:                     # los que se abrieron antes de que se apuntaran, tal como estén ahora
                primero = {}                   # quién lo tenía antes de intercambiarlo: el huevo lo abrió él
                for x in c.execute("SELECT locke,de,a,doy,pido FROM intercambios WHERE estado='hecho' ORDER BY momento,id"):
                    for quien, m in (x["de"], x["doy"]), (x["a"], x["pido"]):
                        primero.setdefault((x["locke"], json.loads(m)["uid"]), quien)
                for j in c.execute("SELECT locke,usuario,estado,cajas FROM jugadores").fetchall():
                    for m in json.loads(j["estado"] or "{}").get("equipo", []) + [m for x in json.loads(j["cajas"] or "[]") for m in x["mons"]]:
                        if not m["huevo"] and not m["nivel_captura"]:
                            c.execute("INSERT OR IGNORE INTO huevos VALUES(?,?,?,?,?,?,?)", (j["locke"], primero.get((j["locke"], m["uid"]), j["usuario"]), m["uid"], m["especie"], m["shiny"], m["lugar"], m.get("origen")))
            c.execute("DROP TABLE IF EXISTS invitaciones")
            for tabla, col, tipo in (("lockes", "gen", "INTEGER"), ("lockes", "publico", "INTEGER NOT NULL DEFAULT 0"), ("lockes", "intercambios", "INTEGER NOT NULL DEFAULT 0"), ("encuentros", "repetido", "INTEGER"), ("jugadores", "regalos", "TEXT"), ("torneos", "cierra", "INTEGER"), ("jugadores", "devolver", "TEXT")):
                if col not in [f["name"] for f in c.execute(f"PRAGMA table_info({tabla})")]:
                    c.execute(f"ALTER TABLE {tabla} ADD COLUMN {col} {tipo}")

    @contextmanager
    def tx(self):
        with self.cerrojo:
            self.con.execute("BEGIN IMMEDIATE")
            try:
                yield self.con
            except BaseException:
                self.con.execute("ROLLBACK")
                raise
            self.con.execute("COMMIT")

    def borrar_lockes(self, ids):
        """Borra lockes enteros, con su historial. Solo se usa desde gestion.py: la web no puede."""
        sobran, en = [], f"IN ({','.join('?' * len(ids))})"
        with self.tx() as c:
            sobran += [("parches", f[0]) for f in c.execute(f"SELECT parche FROM lockes WHERE id {en} AND parche IS NOT NULL UNION SELECT parche FROM roms WHERE locke {en}", (*ids, *ids))]
            sobran += [("partidas", f[0]) for f in c.execute(f"SELECT fichero FROM partidas WHERE locke {en}", ids)]
            sobran += [("parches", f[0]) for f in c.execute(f"SELECT parche FROM roms_antes WHERE locke {en}", ids)]
            sobran += [("partidas", f[0]) for f in c.execute(f"SELECT fichero FROM copias WHERE intercambio IN (SELECT id FROM intercambios WHERE locke {en})", ids)]
            c.execute(f"DELETE FROM copias WHERE intercambio IN (SELECT id FROM intercambios WHERE locke {en})", ids)
            # Los disparadores que protegen el historial se quitan y se vuelven a poner dentro de la misma transacción
            guardas = c.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND name LIKE '%no_borra'").fetchall()
            for g in guardas:
                c.execute(f"DROP TRIGGER {g['name']}")
            for t in ("combates", "inscritos"):
                c.execute(f"DELETE FROM {t} WHERE torneo IN (SELECT id FROM torneos WHERE locke {en})", ids)
            for t in ("torneos", "intercambios", "roms_antes", "mensajes", "historial", "muertes", "encuentros", "huevos", "turnos", "partidas", "roms", "vetados", "miembros", "jugadores"):
                c.execute(f"DELETE FROM {t} WHERE locke {en}", ids)
            c.execute(f"INSERT INTO borrados SELECT id FROM lockes WHERE id {en}", ids)
            c.execute(f"DELETE FROM lockes WHERE id {en}", ids)
            for g in guardas:
                c.execute(g["sql"])
        for x in sobran:
            with suppress(OSError):
                os.remove(os.path.join(self.carpeta, *x))

    def todo(self, sql, *a):
        with self.cerrojo:
            return [dict(f) for f in self.con.execute(sql, a)]

    def uno(self, sql, *a):
        with self.cerrojo:
            f = self.con.execute(sql, a).fetchone()
            return dict(f) if f else None

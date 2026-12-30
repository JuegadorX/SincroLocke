"""Tareas de administración desde la propia máquina: python -m servidor.gestion crear-admin NOMBRE | clave NOMBRE | borrar NOMBRE | borrar-lockes NÚMERO... | cambiar-roms NÚMERO < cambio.roms | aprende < aprende.json"""
import getpass, hashlib, json, os, secrets, sys, time

from . import aprende, validar as v
from .db import Base
from .seguridad import cifrar_clave


def borrar_lockes(db, ids):
    """Enseña lo que hay en cada uno y pide confirmación: no se puede deshacer."""
    cuenta = lambda t, i: db.uno(f"SELECT count(*) n FROM {t} WHERE locke=?", i)["n"]
    for l in (todos := db.todo("SELECT id,nombre FROM lockes ORDER BY id")):
        i = l["id"]
        print(f"{'BORRAR' if i in ids else 'se queda':>8}  {i}  {l['nombre']}: {cuenta('miembros', i)} jugadores, {cuenta('encuentros', i)} encuentros, "
              f"{cuenta('muertes', i)} muertes, {cuenta('partidas', i)} copias de partida")
    if faltan := ids - {l["id"] for l in todos}:
        sys.exit(f"No existe el locke {', '.join(map(str, sorted(faltan)))}. No se ha borrado nada.")
    if input("Se borran para siempre, con su historial y sus partidas. Escribe BORRAR para seguir: ").strip() != "BORRAR":
        sys.exit("No se ha borrado nada.")
    db.borrar_lockes(sorted(ids))
    print("Hecho.")


def cambiar_roms(db, locke, f):
    """Cambia la ROM de cada jugador por otra compatible con su partida, hecha con herramientas/evoluciones.mjs. O todas o ninguna; las de antes se conservan."""
    sha = lambda x: hashlib.sha256(x).hexdigest()
    try:
        fichas = {v.sha(x["antes"]): dict(base_sha=v.sha(x["base_sha"]), final_sha=v.sha(x["final_sha"]), parche_sha=v.sha(x["parche_sha"]), final_tam=v.ent(x["final_tam"], 1, 512 * 2**20), tam=v.ent(x["tam"], 7, 128 * 2**20))
                  for x in json.loads(f.readline(2**20))}
    except (ValueError, KeyError, TypeError):
        sys.exit("Eso no es un cambio.roms. No se ha cambiado nada.")
    creados = []
    try:
        for x in fichas.values():
            d = f.read(x["tam"])
            if sha(d) != x["parche_sha"] or d[:6] != b"SLKP1\n":
                sys.exit("El fichero está dañado. No se ha cambiado nada.")
            x["parche"] = secrets.token_hex(16)
            creados.append(os.path.join(db.carpeta, "parches", x["parche"]))
            with open(creados[-1], "xb") as s:
                s.write(d)
                s.flush()
                os.fsync(s.fileno())
        with db.tx() as c:
            roms = c.execute("SELECT r.*,u.nombre FROM roms r LEFT JOIN usuarios u ON u.id=r.usuario WHERE r.locke=?", (locke,)).fetchall()
            if not roms:
                sys.exit("Ese locke no existe o no tiene una ROM por jugador. No se ha cambiado nada.")
            if all(r["final_sha"] in {x["final_sha"] for x in fichas.values()} for r in roms):
                sys.exit("Este cambio ya estaba hecho.")
            if any(r["final_sha"] not in fichas or fichas[r["final_sha"]]["base_sha"] != r["base_sha"] for r in roms):
                sys.exit("Ese fichero no es para las ROM de este locke. No se ha cambiado nada.")
            for r in roms:
                x = fichas[r["final_sha"]]
                c.execute("UPDATE roms_antes SET nueva_sha=? WHERE locke=? AND nueva_sha=?", (x["final_sha"], locke, r["final_sha"]))
                c.execute("INSERT INTO roms_antes VALUES(?,?,?,?,?,?,?)", (locke, r["final_sha"], x["final_sha"], r["parche"], r["parche_sha"], r["final_tam"], int(time.time())))
                c.execute("UPDATE roms SET parche=?,parche_sha=?,final_sha=?,final_tam=? WHERE id=?", (x["parche"], x["parche_sha"], x["final_sha"], x["final_tam"], r["id"]))
            usados = {fichas[r["final_sha"]]["parche"] for r in roms}
    except BaseException:
        for r in creados:
            os.remove(r)
        raise
    for r in creados:
        if os.path.basename(r) not in usados:
            os.remove(r)
    print(f"Hecho: {len(roms)} ROM cambiadas ({', '.join(r['nombre'] for r in roms if r['nombre']) or 'ninguna repartida'}). Partidas e historial, sin tocar.")


def guardar_aprende(db, f):
    """Guarda los movimientos y evoluciones que saca herramientas/aprende.mjs. Vale también para ROM que se vayan a instalar después."""
    try:
        d = f.read(2**26 + 1)
        fichas = v.lista(json.loads(d) if len(d) <= 2**26 else None, 200, aprende.datos)
    except ValueError:                         # también JSON mal formado y v.Invalido
        sys.exit("Eso no es un aprende.json. No se ha cambiado nada.")
    with db.tx() as c:
        for x in fichas:
            aprende.guardar(c, x)
    faltan = db.uno("SELECT count(*) n FROM (SELECT final_sha FROM roms UNION SELECT final_sha FROM lockes WHERE final_sha IS NOT NULL) WHERE final_sha NOT IN (SELECT final_sha FROM aprende)")["n"]
    print(f"Hecho: movimientos y evoluciones de {len(fichas)} ROM. " + (f"Faltan los de {faltan} ROM en uso." if faltan else "Están los de todas las ROM en uso."))


def main():
    varios = len(sys.argv) > 2 and sys.argv[1] == "borrar-lockes" and all(x.isascii() and x.isdigit() and len(x) < 10 for x in sys.argv[2:])
    solo = sys.argv[1:] == ["aprende"]
    if not varios and not solo and (len(sys.argv) != 3 or sys.argv[1] not in ("crear-admin", "clave", "borrar", "cambiar-roms") or (sys.argv[1] == "cambiar-roms" and not (sys.argv[2].isascii() and sys.argv[2].isdigit() and len(sys.argv[2]) < 10))):
        sys.exit(__doc__)
    os.umask(0o077)
    db = Base(os.environ.get("SINCROLOCKE_DATOS", "datos"))
    if solo:
        return guardar_aprende(db, sys.stdin.buffer)
    if varios:
        return borrar_lockes(db, set(map(int, sys.argv[2:])))
    if sys.argv[1] == "cambiar-roms":
        return cambiar_roms(db, int(sys.argv[2]), sys.stdin.buffer)
    if sys.argv[1] == "borrar":                # cuentas que sobran: nunca una que esté o haya estado jugando
        with db.tx() as c:
            n = c.execute("DELETE FROM usuarios WHERE nombre=? AND admin=0 AND id NOT IN (SELECT usuario FROM miembros UNION SELECT usuario FROM jugadores)", (sys.argv[2],)).rowcount
        sys.exit(None if n else "No existe, es administrador o está en algún locke.")
    try:
        nombre = v.usuario(sys.argv[2])
        clave = v.clave(getpass.getpass("Contraseña (mínimo 10 caracteres): "))
    except v.Invalido as e:
        sys.exit(str(e))
    if clave != getpass.getpass("Repítela: "):
        sys.exit("No coinciden.")
    with db.tx() as c:
        if sys.argv[1] == "crear-admin":
            if c.execute("SELECT 1 FROM usuarios WHERE nombre=?", (nombre,)).fetchone():
                sys.exit("Ese usuario ya existe.")
            c.execute("INSERT INTO usuarios(nombre,clave,admin,creado) VALUES(?,?,1,?)", (nombre, cifrar_clave(clave), int(time.time())))
        else:
            f = c.execute("SELECT id FROM usuarios WHERE nombre=?", (nombre,)).fetchone()
            if not f:
                sys.exit("No existe ese usuario.")
            c.execute("UPDATE usuarios SET clave=? WHERE id=?", (cifrar_clave(clave), f["id"]))
            c.execute("DELETE FROM sesiones WHERE usuario=?", (f["id"],))
    print("Hecho.")


if __name__ == "__main__":
    main()

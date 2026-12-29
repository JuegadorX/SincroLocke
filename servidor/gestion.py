"""Tareas de administración desde la propia máquina: python -m servidor.gestion crear-admin NOMBRE | clave NOMBRE | borrar NOMBRE | borrar-lockes NÚMERO..."""
import getpass, os, sys, time

from . import validar as v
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


def main():
    varios = len(sys.argv) > 2 and sys.argv[1] == "borrar-lockes" and all(x.isascii() and x.isdigit() and len(x) < 10 for x in sys.argv[2:])
    if not varios and (len(sys.argv) != 3 or sys.argv[1] not in ("crear-admin", "clave", "borrar")):
        sys.exit(__doc__)
    os.umask(0o077)
    db = Base(os.environ.get("SINCROLOCKE_DATOS", "datos"))
    if varios:
        return borrar_lockes(db, set(map(int, sys.argv[2:])))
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

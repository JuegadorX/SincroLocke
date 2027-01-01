"""Todo lo que llega de fuera pasa por aquí. Campos desconocidos, tipos raros o valores fuera de rango: rechazado."""
import re


class Invalido(ValueError):
    pass


def ent(v, lo, hi):
    if type(v) is not int or not lo <= v <= hi:
        raise Invalido("número fuera de rango")
    return v


def booleano(v):
    if type(v) is not bool:
        raise Invalido("se esperaba sí/no")
    return v


def texto(v, maximo, minimo=0):
    if type(v) is not str or not minimo <= len(v) <= maximo or any(ord(c) < 32 or 0x7F <= ord(c) < 0xA0 or 0x202A <= ord(c) <= 0x202E or 0x2066 <= ord(c) <= 0x2069 or 0xD800 <= ord(c) <= 0xDFFF for c in v):
        raise Invalido("texto no válido")
    return v


def lista(v, maximo, f):
    if type(v) is not list or len(v) > maximo:
        raise Invalido("lista no válida")
    return [f(x) for x in v]


def dic(v, campos, opcionales=()):
    if type(v) is not dict or set(v) - set(campos) or set(campos) - set(v) - set(opcionales):
        raise Invalido("campos no válidos")
    return {k: campos[k](x) for k, x in v.items()}


def patron(p, mensaje):
    r = re.compile(p)

    def f(v):
        if type(v) is not str or not r.fullmatch(v):
            raise Invalido(mensaje)
        return v
    return f


def rango(lo, hi):
    return lambda v: ent(v, lo, hi)


CARAMELO, REPARTIR, MTS = 50, 216, (328, 419)         # lo que da la app: Carameloraros, el Repartir Experiencia y una MT, de la 1 a la 92
uid = patron(r"[0-9a-f]{8}s?", "identificador no válido")
sha = patron(r"[0-9a-f]{64}", "huella no válida")
turno = patron(r"[0-9a-f]{32}", "turno no válido")
usuario = patron(r"[A-Za-z0-9_\-]{3,20}", "El usuario lleva de 3 a 20 letras, números, guiones o guiones bajos.")


def clave(v):
    if type(v) is not str or not 10 <= len(v) <= 200:
        raise Invalido("La contraseña debe tener al menos 10 caracteres.")
    return texto(v, 200)


_seis = lambda hi: lambda v: lista(v, 6, rango(0, hi)) if type(v) is list and len(v) == 6 else ent(None, 0, 0)

_MON = dict(
    uid=uid, especie=rango(1, 493), mote=lambda v: texto(v, 12), nivel=rango(0, 100), amistad=rango(0, 255), belleza=rango(0, 255), exp=rango(0, 2**32 - 1),
    ps=rango(0, 9999), ps_max=rango(0, 9999), estado=rango(0, 2**32 - 1), objeto=rango(0, 65535), habilidad=rango(0, 255),
    naturaleza=rango(0, 24), movs=lambda v: lista(v, 4, rango(0, 65535)), ivs=_seis(31), evs=_seis(255), shiny=booleano,
    huevo=booleano, genero=rango(0, 3), forma=rango(0, 31), lugar=rango(0, 65535), origen=rango(0, 65535), nivel_captura=rango(0, 127))
mon = lambda v: dic(v, _MON, ("ps", "ps_max", "estado", "amistad", "belleza", "origen"))        # amistad, belleza y origen: no están en lo que se guardó antes de que se mandaran

_caja = lambda v: dic(v, dict(nombre=lambda x: texto(x, 20), mons=lambda x: lista(x, 30, mon)))
_estado = lambda v: dic(v, dict(
    nombre=lambda x: texto(x, 8), entrenador=rango(0, 2**32 - 1), medallas=rango(0, 65535), dinero=rango(0, 999999),
    tiempo=rango(0, 1000 * 3600), mapa=rango(0, 539), bolas=rango(0, 99999), en_combate=booleano,
    equipo=lambda x: lista(x, 6, mon)))


def _suceso(v):
    if type(v) is not dict:
        raise Invalido("suceso no válido")
    t = v.get("tipo")
    comun = dict(tipo=lambda x: x, mapa=rango(0, 539))
    if t == "encuentro":
        return dic(v, comun | dict(mon=mon, bolas=rango(0, 99999), clase=rango(0, 2**32 - 1), evento=booleano), ("evento",))
    if t == "captura":
        return dic(v, comun | dict(uid=uid))
    if t == "muerte":
        return dic(v, comun | dict(mon=mon, rival=rango(0, 493)))
    if t == "activo":
        return dic(v, comun | dict(uid=uid))
    if t == "atras":
        return dic(v, comun | dict(de=rango(0, 1000 * 3600), a=rango(0, 1000 * 3600)))
    if t == "medalla":
        return dic(v, comun | dict(medalla=rango(0, 15), equipo=lambda x: lista(x, 6, lambda y: dic(y, {k: _MON[k] for k in ("uid", "especie", "mote", "nivel")}))))
    if t == "regalo":
        return dic(v, comun | dict(objeto=lambda x: x if type(x) is int and x in (CARAMELO, REPARTIR) else ent(x, *MTS), tiempo=rango(0, 1000 * 3600), prestada=booleano, cuantos=rango(1, 160)), ("cuantos",))
    if t == "gastada":
        return dic(v, comun | dict(objeto=rango(*MTS), tiempo=rango(0, 1000 * 3600)))
    if t == "devuelto":
        return dic(v, comun | dict(estaba=booleano))
    raise Invalido("suceso desconocido")


envio = lambda v: dic(v, dict(
    seguido=booleano, trucos=booleano, estado=_estado, cajas=lambda x: lista(x, 18, _caja),
    sucesos=lambda x: lista(x, 200, _suceso), turno=turno), ("estado", "cajas", "turno"))

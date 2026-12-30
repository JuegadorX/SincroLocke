"""Qué aprende cada especie, cómo evoluciona y qué hacen ataques y habilidades, según la ROM de cada jugador. Lo lee de la ROM la web al subirla o herramientas/aprende.mjs."""
import json

from . import validar as v

MAXIMO, ESPECIES = 2**19, 508                 # 508: las 493, el huevo y las formas con datos propios
_FORMAS = {386: (495, 3), 413: (498, 2), 479: (502, 5), 487: (500, 1), 492: (501, 1)}       # especie: (número de la forma 0, cuántas hay)


def datos(d):
    """`movs[especie]`: [nivel, movimiento]…; `evos[especie]`: [método, dato, a qué especie]…; `ataques[n]`: [tipo, categoría, potencia, precisión, PP, probabilidad, texto]."""
    r = v.dic(d, dict(
        final_sha=v.sha,
        movs=lambda x: v.lista(x, ESPECIES, lambda y: v.lista(y, 40, lambda z: _tupla(z, (1, 100), (1, 467)))),
        evos=lambda x: v.lista(x, 494, lambda y: v.lista(y, 7, lambda z: _tupla(z, (1, 26), (0, 65535), (1, 493)))),
        ataques=lambda x: v.lista(x, 468, _ataque),
        habilidades=lambda x: v.lista(x, 124, _texto)))
    if [len(r[k]) for k in ("movs", "evos", "ataques", "habilidades")] != [ESPECIES, 494, 468, 124]:
        raise v.Invalido("faltan datos")
    return r


def _tupla(z, *rangos):
    if type(z) is not list or len(z) != len(rangos):
        raise v.Invalido("lista no válida")
    return [v.ent(x, *r) for x, r in zip(z, rangos)]


def _ataque(y):
    if type(y) is not list or len(y) != 7:
        raise v.Invalido("lista no válida")
    return _tupla(y[:6], (0, 17), (0, 2), (0, 255), (0, 255), (0, 64), (0, 255)) + [_texto(y[6])]


def _texto(x):
    if type(x) is not str or len(x) > 200 or not all(c.isprintable() for c in x):
        raise v.Invalido("texto no válido")
    return x


def guardar(c, r):
    c.execute("INSERT INTO aprende VALUES(?,?) ON CONFLICT(final_sha) DO UPDATE SET datos=excluded.datos", (r["final_sha"], json.dumps({k: x for k, x in r.items() if k != "final_sha"}, ensure_ascii=False, separators=(",", ":"))))


def familia(d, especie, forma, nivel):
    """Esa especie y todo en lo que puede acabar evolucionando, en orden. Los movimientos por encima de su nivel son un misterio: van con un 0 en vez de cuál es."""
    base, n = _FORMAS.get(especie, (0, 0))
    r, cola = [], [especie]
    while cola:
        x = cola.pop(0)
        if x not in {y["especie"] for y in r}:
            r.append(dict(especie=x, movs=[[k, mov if k <= nivel else 0] for k, mov in d["movs"][base + forma if x == especie and 0 < forma <= n else x]], evos=d["evos"][x]))
            cola += [e[2] for e in d["evos"][x]]
    return r

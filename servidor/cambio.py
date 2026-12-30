"""Intercambios entre dos partidas guardadas. Es lo único del servidor que abre y modifica partidas, y solo toca las cajas del PC.

Formato, según la descompilación de https://github.com/pret/pokeheartgold (src/save.c): el fichero lleva dos copias, en 0 y en 0x40000.
Cada una tiene un bloque general y otro con las cajas, con el mismo número de guardado y su suma al final. El juego carga la más nueva.
"""
import binascii, struct

COPIAS, GENERAL, CAJAS = (0, 0x40000), (0, 0xF628), (0xF700, 0x12310)
MARCA, TAM = 0x20060623, 512 * 1024
MODIFICADAS, TODAS = 0x12004, (1 << 18) - 1             # al guardar, el juego solo escribe las cajas que tiene apuntadas como modificadas
POKEMON = 0x88
ORDEN = [0, 0, 0, 0, 0, 0, 1, 1, 2, 3, 2, 3, 1, 1, 2, 3, 2, 3, 1, 1, 2, 3, 2, 3]     # en qué hueco cae el primer bloque de datos (especie)


class NoVale(ValueError):
    pass


def _bloque(d, copia, donde):
    """Número de guardado del bloque, o None si no está entero."""
    a, n = copia + donde[0], donde[1]
    cuenta, tam, marca, cual, suma = struct.unpack_from("<IIIHH", d, a + n - 16)
    bien = (tam, marca, cual) == (n, MARCA, int(donde is CAJAS)) and binascii.crc_hqx(d[a:a + n - 16], 0xFFFF) == suma
    return cuenta if bien else None


def _copia(d):
    """La que cargaría el juego. Ante cualquier duda, no se toca nada."""
    if len(d) != TAM:
        raise NoVale("la partida guardada no tiene el tamaño correcto")
    g, c = [_bloque(d, x, GENERAL) for x in COPIAS], [_bloque(d, x, CAJAS) for x in COPIAS]
    if all(x is None for x in g) or max((x for x in g + c if x is not None)) == 0xFFFFFFFF:
        raise NoVale("la partida guardada está dañada")
    i = max((0, 1), key=lambda k: -1 if g[k] is None else g[k])
    if c[i] != g[i] or any(x is not None and x > g[i] for x in c):
        raise NoVale("la partida se subió a medio guardar. Tiene que guardar otra vez desde el menú del juego y salir")
    return COPIAS[i]


def leer(d):
    """(entrenador, segundos jugados) de la partida que cargaría el juego."""
    a = _copia(d)
    h, m, s = struct.unpack_from("<HBB", d, a + 0x86)
    return struct.unpack_from("<I", d, a + 0x74)[0], h * 3600 + m * 60 + s


def _descifrar(b, s):
    r = []
    for (w,) in struct.iter_unpack("<H", b):
        s = (s * 0x41C64E6D + 0x6073) & 0xFFFFFFFF
        r.append(w ^ s >> 16)
    return r


def buscar(d, uid, especie):
    """Posición en el fichero de ese Pokémon, si está en el PC."""
    a, pid, vistos = _copia(d) + CAJAS[0], int(uid[:8], 16), []
    for i in range(18):
        for j in range(30):
            p = a + i * 0x1000 + j * POKEMON
            este, marcas, suma = struct.unpack_from("<IHH", d, p)
            if este != pid or not any(d[p:p + POKEMON]):
                continue
            w = _descifrar(d[p + 8:p + POKEMON], suma)
            if marcas & 7 or sum(w) & 0xFFFF != suma:
                raise NoVale("ese Pokémon está dañado en la partida guardada")
            # Los cuatro trozos van barajados según el identificador
            k = 16 * ORDEN[(pid >> 13 & 31) % 24]
            if w[k] == especie:
                vistos.append(p)
    if len(vistos) > 1:
        raise NoVale("ese Pokémon está repetido en el PC")
    return vistos[0] if vistos else None


def sustituir(d, donde, nuevo):
    """La misma partida con otro Pokémon en ese hueco del PC."""
    a, r = _copia(d) + CAJAS[0], bytearray(d)
    assert len(nuevo) == POKEMON and a <= donde < a + 18 * 0x1000
    r[donde:donde + POKEMON] = nuevo
    struct.pack_into("<I", r, a + MODIFICADAS, TODAS)
    struct.pack_into("<H", r, a + CAJAS[1] - 2, binascii.crc_hqx(bytes(r[a:a + CAJAS[1] - 16]), 0xFFFF))
    return bytes(r)


def cambiar(d1, p1, d2, p2):
    a, b = d1[p1:p1 + POKEMON], d2[p2:p2 + POKEMON]
    return sustituir(d1, p1, b), sustituir(d2, p2, a)

"""Lectura mínima de una ROM de NDS: solo la curva de experiencia de cada especie (el randomizador puede cambiarla)."""
import struct


def _fichero(d, ruta):
    fnt, _, fat, _ = struct.unpack_from("<4I", d, 0x40)
    carpeta = 0xF000
    partes = ruta.split("/")
    for n, parte in enumerate(partes):
        p, i, _ = struct.unpack_from("<IHH", d, fnt + 8 * (carpeta & 0xFFF))
        p += fnt
        while True:
            t = d[p]
            if not t:
                raise KeyError(ruta)
            nombre, p = d[p + 1:p + 1 + (t & 127)].decode("latin1"), p + 1 + (t & 127)
            if t & 128:
                if nombre == parte:
                    carpeta = struct.unpack_from("<H", d, p)[0]
                    break
                p += 2
            else:
                if nombre == parte and n == len(partes) - 1:
                    a, b = struct.unpack_from("<2I", d, fat + 8 * i)
                    return d[a:b]
                i += 1


def curvas(rom):
    """Tipo de curva de experiencia (0-5) por especie."""
    d = _fichero(rom, "a/0/0/2")
    n = struct.unpack_from("<H", d, 0x18)[0]
    base = 0x10 + struct.unpack_from("<I", d, 0x14)[0]
    base += struct.unpack_from("<I", d, base + 4)[0] + 8
    return [d[base + struct.unpack_from("<I", d, 0x1C + 8 * i)[0] + 0x13] for i in range(min(n, 494))]


def _exp(c, n):
    if n < 2:
        return 0
    k = n ** 3
    if c == 1:                                    # errática
        return k * (100 - n) // 50 if n <= 50 else k * (150 - n) // 100 if n <= 68 else k * ((1911 - 10 * n) // 3) // 500 if n <= 98 else k * (160 - n) // 100
    if c == 2:                                    # fluctuante
        return k * ((n + 1) // 3 + 24) // 50 if n <= 15 else k * (n + 14) // 50 if n <= 36 else k * (n // 2 + 32) // 50
    if c == 3:                                    # parabólica
        return 6 * k // 5 - 15 * n * n + 100 * n - 140
    return {4: 4 * k // 5, 5: 5 * k // 4}.get(c, k)


TABLA = [[_exp(c, n) for n in range(101)] for c in range(6)]


def nivel(curva, exp):
    t = TABLA[curva if curva < 6 else 0]
    return max(n for n in range(1, 101) if t[n] <= exp)

"""Aplica un parche SLKP1: MAGIA + gzip(n:u32, n×(copiar_desde, copiar_n, nuevos_n):u32, bytes nuevos)."""
import hashlib, struct, zlib

MAGIA, MAX = b"SLKP1\n", 512 * 2**20


class ParcheMalo(ValueError):
    pass


def huella(d):
    return hashlib.sha256(d).hexdigest()


def aplicar(base, parche, base_sha, final_sha, final_tam):
    if huella(base) != base_sha:
        raise ParcheMalo("Tu ROM original no es la misma que la del administrador (tiene que ser la misma edición e idioma, sin modificar).")
    if parche[:6] != MAGIA or not 0 < final_tam <= MAX:
        raise ParcheMalo("El parche del locke está dañado.")
    z = zlib.decompressobj(31)
    try:
        d = z.decompress(parche[6:], final_tam + 64 * 2**20)
    except zlib.error:
        raise ParcheMalo("El parche del locke está dañado.")
    if not z.eof or len(d) < 4:
        raise ParcheMalo("El parche del locke está dañado.")
    n, = struct.unpack_from("<I", d)
    lit = 4 + 12 * n
    if lit > len(d):
        raise ParcheMalo("El parche del locke está dañado.")
    sal, total, vista = [], 0, memoryview(base)
    for desde, copiar, nuevos in struct.iter_unpack("<3I", d[4:lit]):
        total += copiar + nuevos
        if desde + copiar > len(base) or lit + nuevos > len(d) or total > final_tam:
            raise ParcheMalo("El parche del locke está dañado.")
        sal += (vista[desde:desde + copiar], d[lit:lit + nuevos])
        lit += nuevos
    r = b"".join(sal)
    if len(r) != final_tam or huella(r) != final_sha:
        raise ParcheMalo("La ROM resultante no coincide con la del locke.")
    return r

"""Claves, tokens y límites de intentos. Solo biblioteca estándar."""
import hashlib, hmac, secrets, threading, time
from collections import defaultdict, deque

_N, _R, _P = 2**14, 8, 1
_turnos = threading.BoundedSemaphore(2)   # scrypt gasta 16 MB: que nadie tumbe la Raspberry a intentos


def _scrypt(clave, sal, n=_N, r=_R, p=_P):
    with _turnos:
        return hashlib.scrypt(clave.encode(), salt=sal, n=n, r=r, p=p, dklen=32)


def cifrar_clave(clave):
    sal = secrets.token_bytes(16)
    return f"scrypt${_N}${_R}${_P}${sal.hex()}${_scrypt(clave, sal).hex()}"


_FALSA = cifrar_clave(secrets.token_hex(16))


def comprobar_clave(clave, guardada):
    """Con guardada=None (usuario inexistente) tarda lo mismo, para no revelar qué usuarios existen."""
    _, n, r, p, sal, h = (guardada or _FALSA).split("$")
    ok = hmac.compare_digest(_scrypt(clave, bytes.fromhex(sal), int(n), int(r), int(p)), bytes.fromhex(h))
    return ok and guardada is not None


def token_nuevo():
    return secrets.token_urlsafe(32)


def huella(token):
    """En la base de datos solo se guarda la huella: robarla no permite entrar."""
    return hashlib.sha256(token.encode()).hexdigest()


class Limite:
    """Ventana deslizante en memoria: como mucho `maximo` intentos por clave en `segundos`."""

    def __init__(self, maximo, segundos):
        self.maximo, self.segundos = maximo, segundos
        self.golpes = defaultdict(deque)

    def permite(self, clave):
        ahora = time.monotonic()
        if len(self.golpes) > 5000:
            for k in [k for k, v in self.golpes.items() if not v or ahora - v[-1] > self.segundos]:
                del self.golpes[k]
        d = self.golpes[clave]
        while d and ahora - d[0] > self.segundos:
            d.popleft()
        if len(d) >= self.maximo:
            return False
        d.append(ahora)
        return True

    def olvida(self, clave):
        self.golpes.pop(clave, None)

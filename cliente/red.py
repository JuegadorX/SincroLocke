"""Conversación con el servidor. Solo HTTPS con certificado comprobado (o localhost para pruebas), sin seguir redirecciones."""
import http.client, json, ssl
from urllib.parse import urlsplit

MAX = 200 * 2**20


class SinRed(Exception):
    pass


class Rechazado(Exception):
    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo = codigo


def normalizar(url):
    url = url.strip().rstrip("/")
    u = urlsplit(url if "://" in url else "https://" + url)
    local = u.hostname in ("localhost", "127.0.0.1")
    if not u.hostname or u.path or u.query or u.username or not (u.scheme == "https" or (u.scheme == "http" and local)):
        raise ValueError("La dirección tiene que ser del tipo https://nombre.tu-red.ts.net")
    return f"{u.scheme}://{u.netloc}"


class Servidor:
    def __init__(self, url, token=None):
        self.url, self.token = normalizar(url), token

    def pedir(self, metodo, ruta, datos=None, binario=False, cuerpo=None, cabeceras=()):
        u = urlsplit(self.url)
        con = http.client.HTTPSConnection(u.netloc, timeout=60 if cuerpo or binario else 20, context=ssl.create_default_context()) if u.scheme == "https" \
            else http.client.HTTPConnection(u.netloc, timeout=20)
        cab = {"X-Sincrolocke": "1", "Accept": "*/*", **dict(cabeceras)}
        if self.token:
            cab["Authorization"] = "Bearer " + self.token
        if datos is not None:
            cuerpo, cab["Content-Type"] = json.dumps(datos, ensure_ascii=False).encode(), "application/json"
        try:
            con.request(metodo, ruta, cuerpo, cab)
            r = con.getresponse()
            d = r.read(MAX)
        except (OSError, http.client.HTTPException) as e:
            raise SinRed(str(e))
        finally:
            con.close()
        if r.status != 200:
            try:
                m = str(json.loads(d)["error"])[:300]
            except Exception:
                m = f"El servidor ha respondido {r.status}"
            if r.status >= 500:
                raise SinRed(m)
            raise Rechazado(r.status, m)
        if binario:
            return d
        try:
            return json.loads(d)
        except ValueError:
            raise SinRed("Respuesta no válida del servidor")

// Conversación con el servidor, siempre el mismo que sirve esta página. Sin cookies: solo el token de la app.
export class SinRed extends Error {}
export class Rechazado extends Error { constructor(codigo, m) { super(m); this.codigo = codigo; } }

export async function pedir(ruta, { token, datos, cuerpo, cabeceras, binario, urgente, plazo } = {}) {
  const headers = { "X-Sincrolocke": "1", ...cabeceras };
  if (token) headers.Authorization = "Bearer " + token;
  if (datos) headers["Content-Type"] = "application/json";
  let r, d;
  try {
    r = await fetch("/api" + ruta, { method: cuerpo ? "PUT" : datos ? "POST" : "GET", headers, body: cuerpo || (datos && JSON.stringify(datos)), credentials: "omit", redirect: "error", cache: "no-store",
      keepalive: !!urgente, signal: AbortSignal.timeout(plazo || (binario || cuerpo ? 300000 : 20000)) });
    d = r.ok && binario ? new Uint8Array(await r.arrayBuffer()) : await r.json().catch(() => null);
  } catch { throw new SinRed("No hay conexión con el servidor."); }
  if (r.ok && d) return d;
  const m = typeof d?.error === "string" ? d.error : `El servidor ha respondido ${r.status}.`;
  throw r.status >= 500 || r.ok ? new SinRed(m) : new Rechazado(r.status, m);
}

// La partida, sincronizada con el servidor para seguirla en otro dispositivo. La parte del lanzador es cliente/nube.py.
import { leer, poner } from "./almacen.js";
import { pedir, SinRed } from "./red.js";

/** Con qué partida se empieza. `local`: { hay, base, sucio }. Igual que decidir() en cliente/nube.py. */
export function decidir({ hay, base, sucio }, { version, partidas }, propio) {
  const v = t => partidas[t]?.version || 0, sav = v("sav"), punto = v(propio), otro = v(propio === "web" ? "melonds" : "web");
  if (!Object.keys(partidas).length || (hay && version === base)) return { que: "local" };
  const t = x => partidas[x]?.tiempo ?? null, a = t(propio === "web" ? "melonds" : "web"), b = t("sav");
  const casi = punto <= sav && a !== null && b !== null && a - b <= 30;   // cerró nada más guardar: no hay nada que perder
  return { que: hay && sucio ? "conflicto" : "bajar", punto: punto > sav, sin_guardar: otro > Math.max(sav, punto) && !casi };
}

const crc = d => { let c = 0xFFFF; for (const b of d) { c ^= b << 8; for (let i = 8; i--;) c = (c & 0x8000 ? c << 1 ^ 0x1021 : c << 1) & 0xFFFF; } return c; };
/** { id: entrenador, tiempo: segundos } de lo último guardado dentro del juego, o nulos. Igual que leer_partida() en cliente/nube.py. */
export function leerPartida(d) {
  let mejor = { n: -1, id: null, tiempo: null };
  for (const o of [0, 0x40000]) {
    if (!d || d.length < o + 0xF628) continue;
    const v = new DataView(d.buffer, d.byteOffset + o, 0xF628), n = v.getUint32(0xF618, true);
    if (n > mejor.n && v.getUint32(0xF61C, true) === 0xF628 && v.getUint32(0xF620, true) === 0x20060623 && crc(d.subarray(o, o + 0xF618)) === v.getUint16(0xF626, true))
      mejor = { n, id: v.getUint32(0x74, true), tiempo: v.getUint16(0x86, true) * 3600 + v.getUint8(0x88) * 60 + v.getUint8(0x89) };
  }
  return { id: mejor.id, tiempo: mejor.tiempo };
}

const VENTAJA = 1800;
/** Se ha jugado en dos sitios sin sincronizar: ¿sigue la de aquí? Igual que gana_local() en cliente/nube.py, que lo explica. */
export function ganaLocal(l, r) {
  const a = l.tiempo || 0, b = r.tiempo || 0;
  if (l.id === null && r.id !== null) return a > b + VENTAJA;
  if (l.id !== null && (r.id === null || (l.nunca && l.id !== r.id))) return a + VENTAJA >= b;
  return l.t >= r.t;
}

export const gzip = async (d, F = CompressionStream) => new Uint8Array(await new Response(new Blob([d]).stream().pipeThrough(new F("gzip"))).arrayBuffer());
export const gunzip = d => gzip(d, DecompressionStream);

/** Punto guardado ↔ bytes: longitud, ficha en JSON y estado comprimido. */
export function empaquetar({ datos, ...ficha }) {
  const j = new TextEncoder().encode(JSON.stringify(ficha)), r = new Uint8Array(4 + j.length + datos.length);
  new DataView(r.buffer).setUint32(0, j.length, true);
  r.set(j, 4); r.set(datos, 4 + j.length);
  return r;
}
export function desempaquetar(d) {
  const n = new DataView(d.buffer, d.byteOffset, d.length).getUint32(0, true);
  return { ...JSON.parse(new TextDecoder().decode(d.subarray(4, 4 + n))), datos: d.slice(4 + n) };
}

export class Nube {
  constructor({ id, clave, token, corta }) {
    Object.assign(this, { ruta: `/cliente/lockes/${id}/partida`, k: "sync/" + clave, token, corta, espera: new Map(), subiendo: null, cortada: false });
  }

  async abrir(hay) {
    this.local = { base: 0, sucio: hay, ...await leer(this.k) };
    const r = await pedir(this.ruta, { token: this.token, datos: {} });
    this.turno = r.turno;
    return { ...r, local: { ...this.local, hay } };
  }

  baja(tipo) { return pedir(`${this.ruta}/${tipo}`, { token: this.token, binario: true }); }
  apunta(x) { Object.assign(this.local, x); return poner(this.k, this.local); }

  /** Deja algo listo para subir. De cada tipo solo importa lo último. */
  async pon(tipo, datos, tiempo) {
    this.espera.set(tipo, { datos, tiempo });
    await this.apunta({ sucio: true, t: Date.now(), tiempo });
  }

  /** Sube lo pendiente, primero la partida y luego el punto. Si falla la red, se queda para la próxima. */
  subir() {
    return this.subiendo ||= (async () => {
      try {
        while (this.espera.size && !this.cortada) {
          const tipo = this.espera.has("sav") ? "sav" : "web", x = this.espera.get(tipo);
          if (tipo === "sav") x.tiempo = leerPartida(x.datos).tiempo ?? undefined;
          const { version } = await pedir(`${this.ruta}/${tipo}`, { token: this.token, cuerpo: x.datos, cabeceras: { "X-Turno": this.turno, ...(x.tiempo >= 0 ? { "X-Tiempo": String(x.tiempo) } : {}) } });
          if (this.espera.get(tipo) === x) this.espera.delete(tipo);
          await this.apunta({ base: version, sucio: this.espera.size > 0 });
        }
        return !this.cortada;
      } catch (e) {
        if (!(e instanceof SinRed) && e.codigo === 409) { this.cortada = true; this.corta(); }
        return false;
      } finally { this.subiendo = null; }
    })();
  }
}

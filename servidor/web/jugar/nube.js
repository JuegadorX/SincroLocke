// La partida, sincronizada con el servidor para seguirla en otro dispositivo. La parte del lanzador es cliente/nube.py.
import { leer, poner } from "./almacen.js";
import { pedir, SinRed } from "./red.js";

/** Con qué partida se empieza. `local`: { hay, base, sucio }. Igual que decidir() en cliente/nube.py. */
export function decidir({ hay, base, sucio }, { version, partidas }, propio) {
  const v = t => partidas[t]?.version || 0, sav = v("sav"), punto = v(propio), otro = v(propio === "web" ? "melonds" : "web");
  if (!Object.keys(partidas).length || (hay && version === base)) return { que: "local" };
  const t = x => partidas[x]?.tiempo ?? null, a = t(propio === "web" ? "melonds" : "web"), b = t("sav");
  const casi = punto <= sav && a !== null && b !== null && a - b <= 30;   // cerró nada más guardar: no hay nada que perder
  return { que: hay && sucio ? "preguntar" : "bajar", punto: punto > sav, sin_guardar: otro > Math.max(sav, punto) && !casi };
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

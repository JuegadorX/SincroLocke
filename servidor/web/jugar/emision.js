// Manda la pantalla a los del locke que estén mirando. Si no mira nadie, solo espera a que alguien llegue.
import { pedir, SinRed } from "./red.js";

const CADA = 110, CADA_IGUAL = 1000;                  // ms entre imágenes, y si no ha cambiado nada
const espera = ms => new Promise(si => setTimeout(si, ms));

export class Emision {
  constructor(juego, { id, token, alMirar }) {
    Object.assign(this, { juego, token, alMirar, ruta: `/cliente/lockes/${id}/pantalla`, miran: [], fin: false });
    this.lienzo = document.createElement("canvas"); this.lienzo.width = 256; this.lienzo.height = 384;
    this.pinta = this.lienzo.getContext("2d", { alpha: false, willReadFrequently: true });
  }

  /** En un hilo aparte si el navegador puede; si no (iPhone sin actualizar), aquí mismo. */
  async foto() {
    if (this.hilo === undefined) try { this.hilo = typeof OffscreenCanvas === "function" ? new Worker(new URL("./comprimir.js", import.meta.url)) : null; } catch { this.hilo = null; }
    if (this.hilo) {
      const trozos = this.juego.imagenes.map(x => x.data.slice());
      const b = await new Promise(si => { this.hilo.onmessage = e => si(e.data); this.hilo.onerror = () => si(null); this.hilo.postMessage(trozos, trozos.map(x => x.buffer)); });
      if (b) return new Uint8Array(b);
      this.hilo.terminate(); this.hilo = null;
    }
    this.juego.imagenes.forEach((x, i) => this.pinta.putImageData(x, 0, 192 * i));
    const b = await new Promise(si => this.lienzo.toBlob(si, "image/jpeg", .8));
    return b && new Uint8Array(await b.arrayBuffer());
  }

  async ciclo() {
    let antes = null, t = 0;
    while (!this.fin && !this.juego.roto) {
      if (document.hidden) { await espera(1000); continue; }
      const ahora = performance.now();
      try {
        let r;
        if (this.miran.length) {
          const f = await this.foto(), pausa = !this.juego.marcha;
          if (!f) { this.fin = true; break; }
          if (ahora - t < CADA_IGUAL && antes && f.length === antes.length && f.every((x, i) => x === antes[i])) { await espera(CADA); continue; }
          antes = f; t = ahora;
          r = await pedir(this.ruta + (pausa ? "?pausa=1" : ""), { token: this.token, cuerpo: f, cabeceras: { "Content-Type": "image/jpeg" }, plazo: 10000 });
        } else { antes = null; r = await pedir(this.ruta, { token: this.token, datos: {} }); }
        this.pon(r.mirando);
        if (antes) await espera(Math.max(0, CADA - (performance.now() - ahora)));
      } catch (e) {
        this.pon([]);
        if (!(e instanceof SinRed) && e.codigo !== 429) break;      // sesión caducada o fuera del locke: ya lo cuenta el envío de datos
        await espera(5000);
      }
    }
    this.pon([]);
    this.hilo?.terminate(); this.hilo = null;
  }

  pon(l) { if (Array.isArray(l) && l.join() !== this.miran.join()) this.alMirar(l); this.miran = Array.isArray(l) ? l : []; }
}

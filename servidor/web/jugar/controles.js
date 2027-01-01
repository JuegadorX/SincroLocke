import { ajustes, aplicarSitio } from "./botones.js";

// Botones en pantalla, táctil de la consola, mando y teclado. Bits como en emulador/puente.cpp
const BIT = { A: 1, B: 2, Select: 4, Start: 8, der: 16, izq: 32, arr: 64, aba: 128, R: 256, L: 512, X: 1024, Y: 2048 };
const MINIMO = 3;                                     // cuadros que dura como poco una pulsación: un toque rápido no se pierde

/**
 * El botón de acelerar del mando. Suele ser un gatillo analógico: un temblor a medio recorrido, la holgura sin tocarlo
 * o una consola que enseña su mando dos veces no cuentan como más pulsaciones.
 */
export class Gatillo {
  constructor() { this.dentro = false; this.t = -Infinity; }
  /** `valor`: de 0 a 1. Devuelve si es una pulsación nueva. */
  pulsa(valor, ahora) {
    const antes = this.dentro;
    this.dentro = valor > (antes ? .25 : .5);
    if (!this.dentro || antes || ahora - this.t < 200) return false;
    this.t = ahora;
    return true;
  }
}

export class Controles {
  /** `zona`: donde están los botones ([data-tecla] y .cruceta). `tactil`: el lienzo de la pantalla de abajo. */
  constructor(zona, tactil, acelera) {
    this.zona = zona; this.acelera = acelera; this.dedos = new Map(); this.teclas = 0; this.colas = new Map(); this.lapiz = null; this.ultimo = null; this.gatillo = new Gatillo();
    const s = this.corte = new AbortController(), o = { signal: s.signal, passive: false };
    this.configurar();
    addEventListener("resize", () => aplicarSitio(zona), o);
    zona.addEventListener("pointerdown", e => { if (e.target.closest("button, input")) return; e.preventDefault(); this.dedo(e, true); }, o);
    addEventListener("pointermove", e => { if (this.dedos.has(e.pointerId)) this.dedo(e); else if (this.lapiz?.id === e.pointerId) this.punto(e, tactil); }, o);
    for (const t of ["pointerup", "pointercancel"]) addEventListener(t, e => {
      if (this.dedos.delete(e.pointerId)) this.pintar();
      if (this.lapiz?.id === e.pointerId) this.lapiz = null;
    }, o);
    tactil.addEventListener("pointerdown", e => { e.preventDefault(); if (!this.lapiz) { this.lapiz = { id: e.pointerId }; this.punto(e, tactil); } }, o);
    addEventListener("keydown", e => { if (e.target.closest?.("input, textarea")) return;     // escribiendo en el chat
      if (e.code === ajustes.teclas.rapido?.[0] && !e.metaKey && !e.ctrlKey) { e.preventDefault(); if (!e.repeat) acelera(); return; }
      const b = this.teclado[e.code]; if (b && !e.metaKey && !e.ctrlKey) { e.preventDefault(); this.teclas |= b; this.alargar(b); } }, o);
    addEventListener("keyup", e => { this.teclas &= ~(this.teclado[e.code] || 0); }, o);
  }

  /** Lee los ajustes del jugador. Hay que llamarla cada vez que cambian. */
  configurar() {
    const t = Object.entries(ajustes.teclas), m = Object.entries(ajustes.mando);
    this.teclado = Object.fromEntries(t.filter(([b, v]) => v && BIT[b]).map(([b, [c]]) => [c, BIT[b]]));
    this.mando = Object.fromEntries(m.filter(([b, v]) => v !== null && BIT[b]).map(([b, i]) => [i, BIT[b]]));
    this.teclas = 0;
    aplicarSitio(this.zona);
  }

  punto(e, tactil) {
    const r = tactil.getBoundingClientRect(), dentro = (v, m) => Math.max(0, Math.min(m, Math.floor(v)));
    this.lapiz.x = dentro((e.clientX - r.left) / r.width * 256, 255); this.lapiz.y = dentro((e.clientY - r.top) / r.height * 192, 191);
    this.ultimo = { x: this.lapiz.x, y: this.lapiz.y, n: Math.max(this.ultimo?.n || 0, this.ultimo ? 1 : MINIMO) };
  }

  dedo(e, nuevo) {
    const d = this.dedos.get(e.pointerId) || {}, cruz = this.zona.querySelector(".cruceta").getBoundingClientRect();
    const x = e.clientX - cruz.left - cruz.width / 2, y = e.clientY - cruz.top - cruz.height / 2, r = cruz.width / 2;
    if (nuevo) d.cruz = Math.max(Math.abs(x), Math.abs(y)) < r * 1.25;
    let b = 0;
    if (d.cruz) {
      const ax = Math.abs(x), ay = Math.abs(y);
      if (Math.max(ax, ay) > r * .2) {                // cuatro direcciones, y solo cambia de eje si está claro
        const antesH = d.b & (BIT.izq | BIT.der), h = ax * (antesH ? 1.25 : 1) > ay * (d.b && !antesH ? 1.25 : 1);
        b = h ? (x > 0 ? BIT.der : BIT.izq) : (y > 0 ? BIT.aba : BIT.arr);
      }
    } else {
      let cerca = Infinity;
      for (const t of this.zona.querySelectorAll("[data-tecla]")) {
        const q = t.getBoundingClientRect(), dx = Math.max(q.left - e.clientX, 0, e.clientX - q.right), dy = Math.max(q.top - e.clientY, 0, e.clientY - q.bottom), n = Math.hypot(dx, dy);
        if (n < cerca && n < 16) { cerca = n; b = BIT[t.dataset.tecla]; }
      }
    }
    if (b && b !== d.b) this.alargar(b);
    d.b = b;
    this.dedos.set(e.pointerId, d);
    this.pintar();
  }

  pintar() {
    let b = 0;
    for (const d of this.dedos.values()) b |= d.b;
    for (const t of this.zona.querySelectorAll("[data-tecla],[data-dir]")) t.classList.toggle("pulsado", !!(b & BIT[t.dataset.tecla || t.dataset.dir]));
  }

  alargar(b) { this.colas.set(b, MINIMO); }

  soltar() { this.dedos.clear(); this.colas.clear(); this.teclas = 0; this.lapiz = this.ultimo = null; this.pintar(); }

  /** Lo pulsado en este cuadro. */
  leer() {
    let t = this.teclas;
    for (const d of this.dedos.values()) t |= d.b;
    for (const [b, n] of this.colas) { t |= b; if (n > 1) this.colas.set(b, n - 1); else this.colas.delete(b); }
    const mandos = [...navigator.getGamepads?.() || []];
    for (const m of mandos) {
      if (!m) continue;
      m.buttons.forEach((b, i) => { if (b.pressed) t |= this.mando[i] || 0; });
      const [x = 0, y = 0] = m.axes;
      if (Math.max(Math.abs(x), Math.abs(y)) > .5) t |= Math.abs(x) > Math.abs(y) ? (x > 0 ? BIT.der : BIT.izq) : (y > 0 ? BIT.aba : BIT.arr);
    }
    if (this.gatillo.pulsa(Math.max(0, ...mandos.map(m => m?.buttons[ajustes.mando.rapido]?.value || 0)), performance.now())) this.acelera();
    if ((t & 48) === 48) t &= ~48;                    // la cruceta de la consola no puede ir a dos lados opuestos
    if ((t & 192) === 192) t &= ~192;
    const u = this.ultimo, toca = !!(this.lapiz || u?.n > 0);
    if (u && u.n > 0) u.n--;
    if (!toca) this.ultimo = null;
    return [t, toca ? 1 : 0, u?.x || 0, u?.y || 0];
  }

  cerrar() { this.corte.abort(); }
}

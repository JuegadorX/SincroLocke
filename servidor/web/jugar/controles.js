// Botones en pantalla, táctil de la consola, mando y teclado. Bits como en emulador/puente.cpp
const BIT = { A: 1, B: 2, Select: 4, Start: 8, der: 16, izq: 32, arr: 64, aba: 128, R: 256, L: 512, X: 1024, Y: 2048 };
const TECLADO = { KeyX: BIT.A, KeyZ: BIT.B, KeyS: BIT.X, KeyA: BIT.Y, KeyQ: BIT.L, KeyW: BIT.R, Enter: BIT.Start, ShiftRight: BIT.Select, Backspace: BIT.Select,
  ArrowRight: BIT.der, ArrowLeft: BIT.izq, ArrowUp: BIT.arr, ArrowDown: BIT.aba };
const MANDO = [BIT.B, BIT.A, BIT.Y, BIT.X, BIT.L, BIT.R, 0, 0, BIT.Select, BIT.Start, 0, 0, BIT.arr, BIT.aba, BIT.izq, BIT.der];
const MINIMO = 3;                                     // cuadros que dura como poco una pulsación: un toque rápido no se pierde

export class Controles {
  /** `zona`: donde están los botones ([data-tecla] y .cruceta). `tactil`: el lienzo de la pantalla de abajo. */
  constructor(zona, tactil) {
    this.zona = zona; this.dedos = new Map(); this.teclas = 0; this.colas = new Map(); this.lapiz = null; this.ultimo = null;
    const s = this.corte = new AbortController(), o = { signal: s.signal, passive: false };
    zona.addEventListener("pointerdown", e => { if (e.target.closest("button")) return; e.preventDefault(); this.dedo(e, true); }, o);
    addEventListener("pointermove", e => { if (this.dedos.has(e.pointerId)) this.dedo(e); else if (this.lapiz?.id === e.pointerId) this.punto(e, tactil); }, o);
    for (const t of ["pointerup", "pointercancel"]) addEventListener(t, e => {
      if (this.dedos.delete(e.pointerId)) this.pintar();
      if (this.lapiz?.id === e.pointerId) this.lapiz = null;
    }, o);
    tactil.addEventListener("pointerdown", e => { e.preventDefault(); if (!this.lapiz) { this.lapiz = { id: e.pointerId }; this.punto(e, tactil); } }, o);
    addEventListener("keydown", e => { const b = TECLADO[e.code]; if (b && !e.metaKey && !e.ctrlKey) { e.preventDefault(); this.teclas |= b; this.alargar(b); } }, o);
    addEventListener("keyup", e => { this.teclas &= ~(TECLADO[e.code] || 0); }, o);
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
    for (const m of navigator.getGamepads?.() || []) {
      if (!m) continue;
      m.buttons.forEach((b, i) => { if (b.pressed) t |= MANDO[i] || 0; });
      const [x = 0, y = 0] = m.axes;
      if (Math.max(Math.abs(x), Math.abs(y)) > .5) t |= Math.abs(x) > Math.abs(y) ? (x > 0 ? BIT.der : BIT.izq) : (y > 0 ? BIT.aba : BIT.arr);
    }
    if ((t & 48) === 48) t &= ~48;                    // la cruceta de la consola no puede ir a dos lados opuestos
    if ((t & 192) === 192) t &= ~192;
    const u = this.ultimo, toca = !!(this.lapiz || u?.n > 0);
    if (u && u.n > 0) u.n--;
    if (!toca) this.ultimo = null;
    return [t, toca ? 1 : 0, u?.x || 0, u?.y || 0];
  }

  cerrar() { this.corte.abort(); }
}

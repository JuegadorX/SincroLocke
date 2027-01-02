// Giravoltorb sin jugársela: cada tablero nuevo se cambia, antes de que salgan las pistas, por otro con las mismas cartas que se resuelve siempre con lógica.
// Cartas: 1, 2 y 3 son su número; 4 es un Voltorb. El nivel y las fichas que da no cambian. Como el resto de regalos, es igual para todos.
const MAPAS = [536, 537];                             // los casinos de Trigal y Azulona
const V = 4, FILAS = [0, 1, 2, 3, 4], LINEAS = FILAS.flatMap(i => [FILAS.map(k => i * 5 + k), FILAS.map(k => k * 5 + i)]);
const vale = t => t === V ? 0 : t;

/** Las cartas que puede haber en una línea según sus pistas, `[suma][voltorbs]`. Cada carta es un bit, para cruzarlas deprisa. */
const PUEDE = Array.from({ length: 16 }, () => Array.from({ length: 6 }, () => []));
for (let x = 0; x < 1024; x++) {
  const l = FILAS.map(k => (x >> 2 * k & 3) + 1);
  PUEDE[l.reduce((a, t) => a + vale(t), 0)][l.filter(t => t === V).length].push(l.map(t => 1 << t));
}
const VOLTORB = 1 << V, CUALQUIERA = 0b11110;

/** En cuántas tandas se resuelve girando solo cartas seguras, mirando las pistas línea a línea. 0 si en algún momento hay que arriesgar. */
export function tandas(t) {
  const puede = new Uint8Array(25).fill(CUALQUIERA), girada = new Uint8Array(25);
  const casos = LINEAS.map(l => PUEDE[l.reduce((a, i) => a + vale(t[i]), 0)][l.filter(i => t[i] === V).length]);
  let faltan = t.filter(x => x === 2 || x === 3).length;
  for (let n = 1; ; n++) {
    for (let cambia = true; cambia;) {
      cambia = false;
      LINEAS.forEach((l, k) => {
        const u = [0, 0, 0, 0, 0];
        for (const c of casos[k]) if (c.every((b, i) => b & puede[l[i]])) c.forEach((b, i) => { u[i] |= b; });
        l.forEach((i, j) => { if (puede[i] !== u[j]) { puede[i] = u[j]; cambia = true; } });
      });
    }
    let nuevas = 0;
    for (let i = 0; i < 25; i++) if (!girada[i] && !(puede[i] & VOLTORB)) { girada[i] = 1; nuevas++; puede[i] = 1 << t[i]; if (t[i] > 1) faltan--; }
    if (!faltan) return n;
    if (!nuevas) return 0;
  }
}

/** Un tablero con las mismas cartas que se resuelve con lógica: de los primeros que salgan, el de menos tandas. */
export function reparte(t, azar = Math.random) {
  let mejor = null, menos = Infinity;
  const c = [...t];
  for (let i = 0, buenos = 0; i < 6000 && buenos < 12; i++) {
    for (let k = 24; k > 0; k--) { const j = Math.floor(azar() * (k + 1)); [c[k], c[j]] = [c[j], c[k]]; }
    const n = tandas(c);
    if (n) { buenos++; if (n < menos) { menos = n; mejor = [...c]; } }
  }
  return mejor;
}

const pistas = t => [i => FILAS.map(k => k * 5 + i), i => FILAS.map(k => i * 5 + k)].flatMap(l => FILAS.map(i => l(i).reduce((a, k) => a + vale(t[k]), 0)))
  .concat([i => FILAS.map(k => k * 5 + i), i => FILAS.map(k => i * 5 + k)].flatMap(l => FILAS.map(i => l(i).filter(k => t[k] === V).length)));

/** El tablero que hay en `a` (en palabras de 4 bytes), si lo es: 25 cartas de [qué es, marcas, girada], las pistas y el premio. */
function lee(p, a) {
  const q = p.p, t = [];
  if (a < 0 || a + 95 > q.length) return null;
  for (let k = 0; k < 75; k += 3) { const x = q[a + k]; if (x < 1 || x > V || q[a + k + 1] >>> 0 > 15 || q[a + k + 2] >>> 0 > 1) return null; t.push(x); }
  const b = a * 4, premio = p.v.getUint16(b + 326, true);
  if (pistas(t).some((x, i) => p.r[b + 300 + i] !== x) || premio !== Math.min(50000, t.reduce((m, x) => m * (vale(x) || 1), 1)) || p.r[b + 334] > 7) return null;
  let nuevo = p.v.getUint32(b + 320, true) === 0 && p.v.getUint16(b + 324, true) === 0 && p.r[b + 332] === 0;
  for (let k = 0; k < 75; k += 3) if (q[a + k + 1] || q[a + k + 2]) nuevo = false;
  return { a, t, nuevo, clave: t.join("") };
}

/** Busca tableros en toda la memoria. Ocupan 75 palabras seguidas con la misma forma cada 3: basta con asomarse cada 36. */
export function busca(p) {
  const q = p.p, r = new Map(), carta = i => q[i] >= 1 && q[i] <= V && q[i + 1] >>> 0 < 16 && q[i + 2] >>> 0 < 2;
  for (let i = 0; i + 40 < q.length; i += 36) for (let f = 0; f < 3; f++) {
    if (!carta(i + f) || !carta(i + f + 3) || !carta(i + f + 6) || !carta(i + f + 30)) continue;
    for (let k = 0; k < 14; k++) { const x = lee(p, i + f - 3 * k); if (x) r.set(x.a, x); }
  }
  return [...r.values()];
}

export class Casino {
  constructor() { this.vistos = null; }

  /** Hay que llamarla varias veces por segundo. Solo cambia los tableros que ve nacer: en uno que ya estaba al abrir la partida, las pistas pueden estar en pantalla. */
  mirar(p) {
    if (!MAPAS.includes(p.mapa())) { this.vistos = null; return false; }
    const antes = this.vistos;
    let cambiado = false;
    this.vistos = new Map();
    for (const x of busca(p)) {
      if (antes && x.nuevo && antes.get(x.a) !== x.clave && !tandas(x.t)) {
        const t = reparte(x.t);
        if (t) { t.forEach((c, k) => { p.p[x.a + 3 * k] = c; }); pistas(t).forEach((n, k) => { p.r[x.a * 4 + 300 + k] = n; }); x.clave = t.join(""); cambiado = true; }
      }
      this.vistos.set(x.a, x.clave);
    }
    return cambiado;
  }
}

import { nivel } from "./lector.js";

// Lo único que la app escribe en la memoria del juego: el Repartir Experiencia y una MT de Destello, para todos, y Carameloraros por cada medalla.
// Ni la ROM ni la partida guardada se tocan: entran en la partida cuando el jugador guarda, como cualquier otro objeto.
// Si al randomizar ninguna MT enseña Destello, se presta una que el jugador no tenga: lo enseña hasta que se gasta y luego vuelve a su ataque.
export const CARAMELO = 50, REPARTIR = 216, MT1 = 328, DESTELLO = 148;
const OBJETOS = [0, 165], MTS = [215, 101], CLAVE = [165, 50];       // bolsillos: primer hueco y cuántos
const MO = [15, 19, 57, 70, 250, 249, 127, 431], CUANTAS = 92;       // movimientos de las ocho MO: van justo detrás de los de las MT
const PRESTABLES = [90, 87, 58, 82, 83, 32, 42, 43, 27, 21, 10, 6, 44, 17];        // las que aprenden casi todas las especies

const hueco = (p, i) => p.b[3] + 4 * i, cual = (p, i) => p.v.getUint16(hueco(p, i), true), bolsillo = id => id >= MT1 && id < MT1 + CUANTAS ? MTS : OBJETOS;
const pon = (p, i, id, n) => { p.v.setUint16(hueco(p, i), id, true); p.v.setUint16(hueco(p, i) + 2, n, true); };
const busca = (p, [a, n], ids) => { for (let i = a; i < a + n; i++) if (ids.includes(cual(p, i))) return i; return -1; };

/** Cuántos hay en la mochila. */
export const cuantos = (p, id) => { const i = busca(p, bolsillo(id), [id]); return i < 0 ? 0 : p.v.getUint16(hueco(p, i) + 2, true); };
/** Quita uno. Si era el último, el resto del bolsillo se corre un hueco, como hace el juego. */
export function gastar(p, id) {
  const [a, n] = bolsillo(id);
  let i = busca(p, [a, n], [id]);
  if (i < 0) return;
  const quedan = p.v.getUint16(hueco(p, i) + 2, true) - 1;
  if (quedan > 0) return pon(p, i, id, quedan);
  for (; i < a + n - 1 && cual(p, i); i++) pon(p, i, cual(p, i + 1), p.v.getUint16(hueco(p, i + 1) + 2, true));
  if (i === a + n - 1) pon(p, i, 0, 0);
}

/** Hay ROM que suben el nivel con un Carameloraro y no lo quitan de la mochila: serían infinitos. Si el juego no lo resta, lo resta la app. */
export class Caramelos {
  paz = 0; niveles = null; gasto = null;
  /** Se llama con cada lectura. Un caramelo sube justo un nivel, fuera de combate, y deja la experiencia en el mínimo de ese nivel. */
  mirar(p, { en_combate, equipo }, curva) {
    const hay = cuantos(p, CARAMELO), antes = this.niveles;
    this.paz = en_combate ? 0 : this.paz + 1;
    this.niveles = new Map(equipo.map(m => [m.uid, m.nivel]));
    if (this.gasto && hay < this.gasto.hay) this.gasto = null;                       // lo ha restado el juego
    else if (this.gasto && !--this.gasto.quedan) { this.gasto = null; gastar(p, CARAMELO); }
    const justo = m => nivel(curva[m.especie], m.exp) === m.nivel && nivel(curva[m.especie], m.exp - 1) === m.nivel - 1;
    if (antes && this.paz > 40 && this.hay && hay === this.hay && equipo.some(m => !m.huevo && antes.get(m.uid) === m.nivel - 1 && justo(m))) this.gasto = { hay, quedan: 4 };
    this.hay = cuantos(p, CARAMELO);
  }
}

/** ¿Puede sacar Pokémon del agua? Una caña, o la MO de Surf. */
export const pesca = p => busca(p, CLAVE, [445, 446, 447]) >= 0 || busca(p, MTS, [422]) >= 0;

/** Deshace la compresión del código de la ROM (BLZ: se escribe de atrás adelante). */
function descomprimir(d) {
  const v = new DataView(d.buffer, d.byteOffset, d.length), mas = v.getUint32(d.length - 4, true), x = v.getUint32(d.length - 8, true);
  if (!mas) return d;
  const r = new Uint8Array(d.length + mas), fin = d.length - (x & 0xFFFFFF);
  r.set(d);
  let i = d.length - (x >>> 24), w = r.length;
  while (i > fin) {
    const f = r[--i];
    for (let b = 0x80; b && i > fin; b >>= 1)
      if (f & b) {
        i -= 2;
        const y = r[i] | r[i + 1] << 8, q = (y & 0xFFF) + 3;
        for (let l = (y >> 12) + 3; l; l--) { w--; r[w] = r[w + q]; }
      } else r[--w] = r[--i];
  }
  return r;
}

/** Dónde empieza la tabla de movimientos de las MT, o -1. */
function tabla(v) {
  for (let a = 2 * CUANTAS; a + 16 <= v.byteLength; a += 4) if (v.getUint16(a, true) === MO[0] && MO.every((m, k) => v.getUint16(a + 2 * k, true) === m)) return a - 2 * CUANTAS;
  return -1;
}

/** Qué enseña cada MT en esta ROM, de la 1 a la 92. null si no se encuentra. */
export function ensenan(rom) {
  const v = new DataView(rom.buffer, rom.byteOffset, rom.length), de = v.getUint32(0x20, true), base = v.getUint32(0x28, true);
  let c = rom.slice(de, de + v.getUint32(0x2C, true));
  let w = new DataView(c.buffer), p = 0;
  while (p + 4 <= c.length && w.getUint32(p, true) !== 0xDEC00621) p += 4;
  if (p < 8 || p + 4 > c.length) return null;
  const fin = w.getUint32(p - 8, true);
  if (fin) { c = descomprimir(c.subarray(0, fin - base)); w = new DataView(c.buffer, c.byteOffset, c.length); }
  const a = tabla(w);
  return a < 0 ? null : Array.from({ length: CUANTAS }, (_, i) => w.getUint16(a + 2 * i, true));
}

/** Deja cada MT con el movimiento de su ROM, salvo la prestada, que enseña Destello. */
export function ajustar(p, mts, prestada) {
  p.mts ??= tabla(p.v);
  if (p.mts < 0) return false;
  mts.forEach((m, i) => { const x = MT1 + i === prestada ? DESTELLO : m; if (p.v.getUint16(p.mts + 2 * i, true) !== x) p.v.setUint16(p.mts + 2 * i, x, true); });
  return true;
}

/** La MT de Destello que le toca: la de su ROM, si la hay, o una prestada que no tenga. `llevan`: objetos que llevan sus Pokémon. */
export function elegir(p, mts, llevan) {
  const suya = mts.indexOf(DESTELLO);
  if (suya >= 0) return { objeto: MT1 + suya, prestada: false };
  const n = PRESTABLES.find(n => !cuantos(p, MT1 + n - 1) && !llevan.includes(MT1 + n - 1));
  return n ? { objeto: MT1 + n - 1, prestada: true } : null;
}

/** Dónde está el jugador, casilla a casilla. */
export const sitio = p => [0, 8, 12].map(k => p.v.getInt32(p.b[5] + k, true));
/** Ha pasado de una casilla a la de al lado: está andando, así que ni tiene la mochila abierta ni está guardando. */
export const anda = (a, b) => !!a && a[0] === b[0] && Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]) === 1;

/** Mete un objeto en la mochila como lo haría el juego: en el primer hueco, y las MT, por orden. */
export function meter(p, id, mas = 1) {
  const [a, n] = bolsillo(id), ya = busca(p, [a, n], [id]);
  if (ya >= 0) { const c = p.v.getUint16(hueco(p, ya) + 2, true); const cabe = c + mas <= (a === MTS[0] ? 99 : 999); if (cabe) pon(p, ya, id, c + mas); return cabe; }
  let i = a;
  while (i < a + n && cual(p, i)) i++;
  if (i === a + n) return false;
  if (a === MTS[0]) for (; i > a && cual(p, i - 1) > id; i--) pon(p, i, cual(p, i - 1), p.v.getUint16(hueco(p, i - 1) + 2, true));
  pon(p, i, id, mas);
  return true;
}

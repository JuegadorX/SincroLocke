// Lo único que la app escribe en la memoria del juego: el Repartir Experiencia y la MT de Destello, para todos.
// Ni la ROM ni la partida guardada se tocan: entran en la partida cuando el jugador guarda, como cualquier otro objeto.
export const REPARTIR = 216, MT70 = 397;
const OBJETOS = [0, 165], MTS = [215, 101], CLAVE = [165, 50];       // bolsillos: primer hueco y cuántos
const MO = [15, 19, 57, 70, 250, 249, 127, 431], DESTELLO = 148;     // movimientos de las ocho MO: van justo detrás de los de las 92 MT

const hueco = (p, i) => p.b[3] + 4 * i, cual = (p, i) => p.v.getUint16(hueco(p, i), true);
const pon = (p, i, id, n) => { p.v.setUint16(hueco(p, i), id, true); p.v.setUint16(hueco(p, i) + 2, n, true); };
const busca = (p, [a, n], ids) => { for (let i = a; i < a + n; i++) if (ids.includes(cual(p, i))) return true; return false; };

export const tiene = (p, id) => busca(p, id === MT70 ? MTS : OBJETOS, [id]);
/** ¿Puede sacar Pokémon del agua? Una caña, o la MO de Surf. */
export const pesca = p => busca(p, CLAVE, [445, 446, 447]) || busca(p, MTS, [422]);

/** Al randomizar, la MT70 dejó de enseñar Destello. Se le devuelve en la copia del código que está en memoria. */
export function devolverDestello(p) {
  if (p.mts === undefined) {
    p.mts = null;
    for (let i = p.p.indexOf(MO[0] | MO[1] << 16); i >= 0; i = p.p.indexOf(MO[0] | MO[1] << 16, i + 1))
      if (i >= 46 && MO.every((m, k) => p.v.getUint16(i * 4 + 2 * k, true) === m)) { p.mts = i * 4 - 2 * 92; break; }
  }
  if (p.mts === null) return false;
  const a = p.mts + 2 * 69;
  if (p.v.getUint16(a, true) !== DESTELLO) p.v.setUint16(a, DESTELLO, true);
  return true;
}

/** Dónde está el jugador, casilla a casilla. */
export const sitio = p => [0, 8, 12].map(k => p.v.getInt32(p.b[5] + k, true));
/** Ha pasado de una casilla a la de al lado: está andando, así que ni tiene la mochila abierta ni está guardando. */
export const anda = (a, b) => !!a && a[0] === b[0] && Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]) === 1;

/** Mete un objeto en la mochila como lo haría el juego: en el primer hueco, y las MT, por orden. */
export function meter(p, id) {
  const [a, n] = id === MT70 ? MTS : OBJETOS;
  let i = a;
  while (i < a + n && cual(p, i)) i++;
  if (i === a + n) return false;
  if (id === MT70) for (; i > a && cual(p, i - 1) > id; i--) pon(p, i, cual(p, i - 1), p.v.getUint16(hueco(p, i - 1) + 2, true));
  pon(p, i, id, 1);
  return true;
}

// Daño de un ataque, sin nada de pantalla. `reglas` es la generación con la que se juega: 4, el propio HeartGold, o la del Custom Game de Showdown.
// Las cuentas y sus redondeos siguen a Pokémon Showdown (MIT), con la que se han comparado.

const NORMAL = 0, LUCHA = 1, VOLADOR = 2, TIERRA = 4, ROCA = 5, FANTASMA = 7, ACERO = 8, NINGUNO = 9, FUEGO = 10, AGUA = 11, PLANTA = 12, ELECTRICO = 13, HIELO = 15, HADA = 18;
export const TIPOS = ["Normal", "Lucha", "Volador", "Veneno", "Tierra", "Roca", "Bicho", "Fantasma", "Acero", "???", "Fuego", "Agua", "Planta", "Eléctrico", "Psíquico", "Hielo", "Dragón", "Siniestro", "Hada"];
// Una fila por tipo que ataca y una letra por tipo que defiende: «m» es la mitad
const TABLA = ("11111m10m1111111111 21mm12m0211111m212m 12111m21m1112m11111 111mmm1m01112111112 110212m12121m211111 1m21m121m1211112111 1mmm111mm1m1212112m 01111112111111211m1 11111211m1mm1m12112 " +
  "1111111111111111111 11111m2121mm2112m11 11112211112mm111m11 11mm22m1m1m2m111m11 112101111112mm11m11 12121111m11111m1101 11212111m1mm211m211 11111111m1111111210 1m111112111111211mm 121m1111m1m11111221").split(" ").map(f => [...f].map(x => x === "m" ? .5 : +x));
const CON_HADA = { 35: [18, 18], 36: [18, 18], 39: [0, 18], 40: [0, 18], 122: [14, 18], 173: [18, 18], 174: [0, 18], 175: [18, 18], 176: [18, 2], 183: [11, 18], 184: [11, 18], 209: [18, 18], 210: [18, 18], 280: [14, 18], 281: [14, 18], 282: [14, 18], 298: [0, 18], 303: [8, 18], 439: [14, 18], 468: [18, 2] };
const ROTOM = [FANTASMA, FUEGO, AGUA, HIELO, VOLADOR, PLANTA];

/** Los dos tipos de una especie; si solo tiene uno, repetido. */
export function tiposDe(T, especie, forma = 0, reglas = 4) {
  if (reglas >= 6 && CON_HADA[especie]) return CON_HADA[especie];
  if (especie === 493) return [forma, forma];
  if (especie === 413 && forma) return [6, forma === 1 ? TIERRA : ACERO];
  if (especie === 492 && forma) return [PLANTA, VOLADOR];
  if (especie === 479 && reglas >= 5) return [ELECTRICO, ROTOM[forma] ?? FANTASMA];
  return T.tipos[especie];
}
/** Cuánto le hace un tipo a otro. */
export const contra = (a, d, reglas) => reglas < 6 && (a === HADA || d === HADA) ? 1 : reglas < 6 && d === ACERO && (a === FANTASMA || a === 17) ? .5 : TABLA[a][d];

/** Los tipos que no le hacen nada por su habilidad. */
const absorbe = (hab, tipo, reglas) => ({ [ELECTRICO]: [10, 78, reglas >= 5 && 31], [AGUA]: [11, 87, reglas >= 5 && 114], [FUEGO]: [18], [TIERRA]: [26] })[tipo]?.includes(hab) ?? false;
/** Lo que le hace cada tipo, contando su habilidad y si lleva Bola Férrea: [tipo, por cuánto], de más a menos. */
export function debilidades(p, reglas) {
  const hab = p.habilidad, enTierra = p.habilidad !== 103 && p.objeto === 278;
  return TIPOS.map((_, t) => {
    if (t === NINGUNO || t === HADA && reglas < 6) return null;
    let x = [...new Set(p.tipos)].reduce((s, d) => s * (contra(t, d, reglas) || (enTierra && t === TIERRA ? 1 : 0)), 1);
    if (enTierra && t === TIERRA && reglas >= 5 && p.tipos.includes(VOLADOR)) x = 1;
    if (absorbe(hab, t, reglas) && !(t === TIERRA && enTierra) || hab === 25 && x <= 1) x = 0;
    if (hab === 47 && (t === FUEGO || t === HIELO) || hab === 85 && t === FUEGO) x /= 2;
    if (hab === 87 && t === FUEGO) x *= 1.25;
    if ((hab === 111 || hab === 116) && x > 1) x *= .75;
    return [t, x];
  }).filter(Boolean).sort((a, b) => b[1] - a[1]);
}

const FORMAS = { "386/1": [50, 180, 20, 150, 180, 20], "386/2": [50, 70, 160, 90, 70, 160], "386/3": [50, 95, 90, 180, 95, 90], "413/1": [60, 79, 105, 36, 59, 85], "413/2": [60, 69, 95, 36, 69, 95],
  ...Object.fromEntries([1, 2, 3, 4, 5].map(i => ["479/" + i, [50, 65, 107, 86, 105, 107]])), "487/1": [150, 120, 100, 90, 120, 100], "492/1": [100, 103, 75, 127, 120, 75] };
/** Lo mismo que `estadisticas` en fuerza.py. Orden del juego: PS, Ataque, Defensa, Velocidad, At. Esp., Def. Esp. */
export function estadisticas(G, m, gen) {
  const base = FORMAS[`${m.especie}/${m.forma}`] || G.cambios[gen]?.stats?.[m.especie] || G.stats[m.especie], n = m.nivel, r = base.map((b, i) => Math.trunc((2 * b + m.ivs[i] + (m.evs[i] >> 2)) * n / 100) + 5);
  r[0] = m.especie === 292 ? 1 : r[0] + n + 5;
  const sube = (m.naturaleza / 5 | 0) + 1, baja = m.naturaleza % 5 + 1;
  if (sube !== baja) { r[sube] = Math.trunc(r[sube] * 110 / 100); r[baja] = Math.trunc(r[baja] * 90 / 100); }
  return r;
}

const DOBLE = [24, 41, 155, 458], VARIOS = [3, 4, 31, 42, 131, 140, 154, 198, 292, 331, 333, 350], PUNO = [4, 5, 7, 8, 9, 146, 183, 223, 264, 309, 325, 327, 359, 409, 418], RETROCESO = [26, 36, 38, 66, 136, 344, 394, 413, 452, 457], SONIDO = [173, 253, 304, 405, 448];
const NI_IDEA = { 68: "Depende del golpe que reciba", 117: "Depende del golpe que reciba", 243: "Depende del golpe que reciba", 368: "Depende del golpe que reciba", 251: "Depende de todo su equipo", 255: "Depende de cuánto haya acumulado", 363: "Depende de la baya que lleve", 374: "Depende del objeto que lance" };
const NOTA = { 153: "Se debilita", 120: "Se debilita", 205: "El primer golpe: cada turno pega el doble", 301: "El primer golpe: cada turno pega el doble", 210: "El primer golpe: si repite, pega el doble", 228: "El doble si el rival se va", 279: "El doble si le han pegado antes en ese turno", 419: "El doble si le han pegado antes en ese turno",
  371: "El doble si pega el segundo", 372: "El doble si ya le han pegado en ese turno", 376: "Más cuando le quedan pocos PP", 173: "Solo si él está dormido", 252: "Solo el primer turno", 264: "Solo si no le pegan antes", 389: "Solo si el rival va a atacar", 217: "A veces cura al rival en vez de pegarle" };
const POTENCIADORES = [[251], [241, 303], [244, 306], [245, 304], [237, 305], [238, 309, 315], [222, 308], [247, 310], [233, 313], [], [249, 298], [243, 254, 299, 317], [239, 301, 318], [242, 300], [248, 307, 314], [246, 302], [250, 311], [240, 312], []];
const TABLAS = { 298: 10, 299: 11, 300: 13, 301: 12, 302: 15, 303: 1, 304: 3, 305: 4, 306: 2, 307: 14, 308: 6, 309: 5, 310: 7, 311: 16, 312: 17, 313: 8 }, BAYAS = { 184: 10, 185: 11, 186: 13, 187: 12, 188: 15, 189: 1, 190: 3, 191: 4, 192: 2, 193: 14, 194: 6, 195: 5, 196: 7, 197: 16, 198: 17, 199: 8, 200: 0 };
const ORBES = { 135: [483, 8, 16], 136: [484, 11, 16], 112: [487, 7, 16] }, LENTOS = [215, 278, 289, 290, 291, 292, 293, 294], APURO = { 65: PLANTA, 66: FUEGO, 67: AGUA, 68: 6 };
const DE_ESCUDO = [4, 5, 6, 10, 11, 18, 25, 26, 31, 43, 47, 63, 75, 78, 85, 87, 111, 114, 116, 122];       // las que se salta Rompemoldes

// Los multiplicadores se encadenan en fracciones de 4096, como en el juego
const cadena = l => l.reduce((m, x) => m * Math.trunc(x * 4096) + 2048 >>> 12, 4096), por = (v, m) => Math.trunc((v * m + 2047) / 4096), X12 = 4915 / 4096, X11 = 4505 / 4096;
const escalon = (v, n) => Math.floor(n >= 0 ? v * (2 + n) / 2 : v * 2 / (2 - n));
const objetoDe = p => p.habilidad === 103 ? 0 : p.objeto;                                                          // Zoquete no usa el suyo

function velocidad(p, clima, reglas) {
  const o = objetoDe(p), l = [];
  if (p.habilidad === 95 && p.estado) l.push(1.5);
  if (p.habilidad === 33 && clima === "lluvia" || p.habilidad === 34 && clima === "sol") l.push(2);
  if (p.habilidad === 112) l.push(.5);
  if (o === 287) l.push(1.5);
  if (LENTOS.includes(p.objeto)) l.push(.5);
  const v = por(escalon(p.est[3], p.sube[3]), cadena(l));
  return p.estado === "paralizado" && p.habilidad !== 95 ? Math.floor(v * (reglas >= 7 ? .5 : .25)) : v;
}
const climaDe = (a, b, clima) => [a, b].some(p => [13, 76].includes(p.habilidad)) ? "" : clima;             // Aclimatación y Bucle Aire lo anulan
export const rapidez = (p, otro, clima, reglas) => velocidad(p, climaDe(p, otro, clima), reglas);

/** Todo lo que puede quitar, con su probabilidad: Map(daño → probabilidad). */
const suma = (a, b) => { const r = new Map(); for (const [x, p] of a) for (const [y, q] of b) r.set(x + y, (r.get(x + y) || 0) + p * q); return r; };
const mezcla = l => { const r = new Map(); for (const [m, w] of l) for (const [x, p] of m) r.set(x, (r.get(x) || 0) + p * w); return r; };
const fijo = n => new Map([[n, 1]]);
const hasta = (m, ps) => { let s = 0; for (const [x, p] of m) if (x >= ps) s += p; return s; };

/** `a` ataca a `d` con `mov`: [número, tipo, categoría, potencia]. Los dos: { especie, nivel, habilidad, objeto, amistad, genero, ivs, est, tipos, ps, estado, sube, peso, reflejo, pantalla }. */
export function golpe(a, d, mov, reglas, { clima: cielo = "", critico = false } = {}) {
  const [id, , cat] = mov, clima = climaDe(a, d, cielo), hab = a.habilidad, objA = objetoDe(a), objD = objetoDe(d);
  const nada = porque => ({ eficacia: 0, porque });
  let tipo = mov[1], pot = mov[3];
  if (cat === 2) return { estado: true };
  if (NI_IDEA[id]) return { nota: NI_IDEA[id] };
  const defensa = hab === 104 && DE_ESCUDO.includes(d.habilidad) ? 0 : d.habilidad;

  // --- de qué tipo es ---
  if (id === 237) tipo = [1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 16, 17][Math.floor(a.ivs.reduce((s, x, i) => s + ((x & 1) << i), 0) * 15 / 63)];
  if (id === 449) tipo = TABLAS[objA] ?? tipo;
  if (id === 311 && clima) { tipo = { sol: FUEGO, lluvia: AGUA, arena: ROCA, granizo: HIELO }[clima]; pot *= 2; }
  if ((id === 248 || id === 353) && reglas < 5) tipo = NINGUNO;
  const cambiado = hab === 96 && (reglas < 5 || ![237, 449, 311].includes(id));
  if (cambiado) tipo = NORMAL;

  // --- a quién no le afecta ---
  const aTierra = objD === 278, alma = hab === 113 && (tipo === NORMAL || tipo === LUCHA);
  let eficacia = 1;
  for (const t of new Set(d.tipos)) { const x = contra(tipo, t, reglas); eficacia *= x || (aTierra && tipo === TIERRA || alma ? 1 : 0); }
  if (aTierra && tipo === TIERRA && reglas >= 5 && d.tipos.includes(VOLADOR)) eficacia = 1;
  if (!eficacia) return nada("No le afecta");
  if (absorbe(defensa, tipo, reglas) && !(tipo === TIERRA && aTierra) || defensa === 43 && SONIDO.includes(id) || defensa === 6 && (id === 120 || id === 153)
    || defensa === 25 && eficacia <= 1 && tipo !== NINGUNO) return nada("No le afecta por su habilidad");
  if (id === 138 && d.estado !== "dormido") return nada("Solo si el rival está dormido");

  const max = a.est[0], maxD = d.est[0], fin = (m, x = {}) => resumen(m, d.ps, { tipo, eficacia, nota: NOTA[id], ...x });
  // --- los que quitan siempre lo mismo ---
  if ([12, 32, 90, 329].includes(id)) return a.nivel < d.nivel || defensa === 5 ? nada(defensa === 5 ? "No le afecta por su habilidad" : "Falla: tiene menos nivel") : fin(fijo(maxD), { eficacia: 1, precision: 30 + a.nivel - d.nivel });
  if (id === 69 || id === 101) return fin(fijo(a.nivel), { eficacia: 1 });
  if (id === 49 || id === 82) return fin(fijo(id === 49 ? 20 : 40), { eficacia: 1 });
  if (id === 162) return fin(fijo(Math.max(1, d.ps >> 1)), { eficacia: 1, nota: "Siempre la mitad de los PS que le queden", decrece: true });
  if (id === 283) return d.ps > a.ps ? fin(fijo(d.ps - a.ps), { eficacia: 1, nota: "Lo deja con los mismos PS que él", decrece: true }) : nada("Solo si el rival tiene más PS que él");
  if (id === 149) return fin(mezcla(Array.from({ length: 101 }, (_, i) => [fijo(Math.max(1, Math.floor((50 + i) * a.nivel / 100))), 1 / 101])), { eficacia: 1 });

  // --- la potencia ---
  const kilos = d.peso, queda = (n, l) => { const x = Math.max(1, Math.floor(a.ps * n / max)); return l.find(([y]) => x < y)[1]; };
  let potencias = null;
  if (id === 222) potencias = [[10, .05], [30, .1], [50, .2], [70, .3], [90, .2], [110, .1], [150, .05]];
  else if (id === 217) potencias = [[0, .2], [40, .4], [80, .3], [120, .1]];
  else if (id === 216) pot = Math.floor(a.amistad * 10 / 25) || 1;
  else if (id === 218) pot = Math.floor((255 - a.amistad) * 10 / 25) || 1;
  else if (id === 237) pot = reglas >= 6 ? 60 : Math.floor(a.ivs.reduce((s, x, i) => s + ((x >> 1 & 1) << i), 0) * 40 / 63) + 30;
  else if (id === 67 || id === 447) pot = kilos >= 2000 ? 120 : kilos >= 1000 ? 100 : kilos >= 500 ? 80 : kilos >= 250 ? 60 : kilos >= 100 ? 40 : 20;
  else if (id === 175 || id === 179) pot = reglas < 5 ? queda(64, [[2, 200], [6, 150], [13, 100], [22, 80], [43, 40], [99, 20]]) : queda(48, [[2, 200], [5, 150], [10, 100], [17, 80], [33, 40], [99, 20]]);
  else if (id === 360) pot = Math.min(150, Math.floor(25 * velocidad(d, clima, reglas) / Math.max(1, velocidad(a, clima, reglas))) + 1);
  else if (id === 284 || id === 323) pot = Math.max(1, Math.floor(pot * a.ps / max));
  else if (id === 378 || id === 462) pot = reglas < 5 ? Math.floor(d.ps * 120 / maxD) + 1 : Math.floor(Math.floor((12000 * Math.floor(d.ps * 4096 / maxD) + 2047) / 4096) / 100) || 1;
  else if (id === 386) pot = Math.min(200, 60 + 20 * d.sube.reduce((s, x) => s + Math.max(0, x), 0));
  else if (id === 376) pot = 40;
  else if (id === 265 && d.estado === "paralizado" || id === 358 && d.estado === "dormido") pot *= 2;

  const fisico = cat === 0, especial = !fisico, apurado = a.ps <= max / 3 && APURO[hab] === tipo;
  const conMods = p => {
    const l = [];
    if (hab === 101 && p <= 60) l.push(1.5);
    if (hab === 79 && a.genero < 2 && d.genero < 2) l.push(a.genero === d.genero ? 1.25 : .75);
    if (hab === 89 && PUNO.includes(id) || hab === 120 && RETROCESO.includes(id) || cambiado && reglas >= 7) l.push(X12);
    if (reglas < 5 && apurado) l.push(1.5);
    if (defensa === 87 && tipo === FUEGO) l.push(1.25);
    if (reglas < 5 && (defensa === 47 && (tipo === FUEGO || tipo === HIELO) || defensa === 85 && tipo === FUEGO)) l.push(.5);
    if (id === 263 && a.estado && a.estado !== "dormido" || id === 362 && d.ps * 2 <= maxD) l.push(2);
    if (id === 76 && clima && clima !== "sol") l.push(.5);
    if (id === 282 && reglas >= 6 && d.objeto) l.push(1.5);
    if (POTENCIADORES[tipo].includes(objA) || ORBES[objA]?.[0] === a.especie && ORBES[objA].slice(1).includes(tipo) || objA === 225 && reglas >= 7 && [380, 381].includes(a.especie) && (tipo === 14 || tipo === 16)) l.push(X12);
    if (objA === 266 && fisico || objA === 267 && especial) l.push(X11);
    if (objA === 236 && a.especie === 25 && reglas < 5) l.push(2);
    return Math.max(1, por(p, cadena(l)));
  };

  // --- con qué ataca y con qué se defiende ---
  const crit = critico && defensa !== 4 && defensa !== 75, iA = fisico ? 1 : 4, iD = fisico ? 2 : 5;
  let at = escalon(a.est[iA], crit ? Math.max(0, a.sube[iA]) : a.sube[iA]), df = escalon(d.est[iD], crit ? Math.min(0, d.sube[iD]) : d.sube[iD]);
  const mA = [], mD = [], sol = clima === "sol";
  if (fisico) {
    if (hab === 55) at = por(at, 6144);
    if (hab === 37 || hab === 74) mA.push(2);
    if (hab === 62 && a.estado) mA.push(1.5);
    if (hab === 112) mA.push(.5);
    if (hab === 122 && sol && (reglas < 5 || a.especie === 421)) mA.push(1.5);
    if (objA === 220) mA.push(1.5);
    if (objA === 258 && [104, 105].includes(a.especie)) mA.push(2);
    if (defensa === 63 && d.estado) mD.push(1.5);
    if (objD === 257 && d.especie === 132) mD.push(2);
  } else {
    if (hab === 94 && sol) mA.push(1.5);
    if (objA === 297 || objA === 225 && reglas < 7 && [380, 381].includes(a.especie)) mA.push(1.5);
    if (objA === 226 && a.especie === 366) mA.push(2);
    if (defensa === 122 && sol && (reglas < 5 || d.especie === 421) || objD === 225 && reglas < 7 && [380, 381].includes(d.especie)) mD.push(1.5);
    if (objD === 227 && d.especie === 366) mD.push(2);
    if (clima === "arena" && d.tipos.includes(ROCA)) df = por(df, 6144);
  }
  if (objA === 236 && a.especie === 25 && reglas >= 5) mA.push(2);
  if (reglas >= 5 && apurado) mA.push(1.5);
  if (reglas >= 5 && (defensa === 47 && (tipo === FUEGO || tipo === HIELO) || defensa === 85 && tipo === FUEGO)) mA.push(.5);
  at = por(at, cadena(mA)); df = por(df, cadena(mD));
  if (reglas < 5 && (id === 120 || id === 153)) df = Math.max(1, df >> 1);

  // --- y la cuenta ---
  const muro = !crit && id !== 280 && (fisico ? d.reflejo : d.pantalla), quemado = a.estado === "quemado" && fisico && hab !== 62;
  const delTiempo = tipo === AGUA && clima === "lluvia" || tipo === FUEGO && sol ? 1.5 : tipo === FUEGO && clima === "lluvia" || tipo === AGUA && sol ? .5 : 1;
  const propio = tipo === NINGUNO || !a.tipos.includes(tipo) ? 1 : hab === 91 ? 2 : 1.5;
  const tirada = (p, primero) => {
    let n = Math.trunc(Math.trunc(Math.trunc(2 * a.nivel / 5 + 2) * conMods(p) * at / df) / 50);
    if (reglas < 5) {
      if (quemado) n = por(n, 2048);
      if (muro) n = por(n, 2048);
      n = por(n, cadena([delTiempo])) + 2;
      if (crit) n *= 2;
      if (objA === 270) n = Math.floor(n * 1.3);
    } else {
      n = por(n + 2, cadena([delTiempo]));
      if (crit) n = Math.trunc(n * (reglas >= 6 ? 1.5 : 2));
    }
    const l = [];
    if (reglas >= 5 && muro) l.push(.5);
    if (hab === 97 && crit) l.push(1.5);
    if (hab === 110 && eficacia < 1) l.push(2);
    if ((defensa === 111 || defensa === 116) && eficacia > 1) l.push(.75);
    if (objA === 268 && eficacia > 1) l.push(X12);
    if (objA === 270 && reglas >= 5) l.push(5324 / 4096);
    if (primero && BAYAS[objD] === tipo && (eficacia > 1 || tipo === NORMAL)) l.push(.5);
    const m = cadena(l), r = new Map();
    for (let i = 85; i <= 100; i++) {
      let x = por(Math.trunc(n * i / 100), propio * 4096);
      if (eficacia >= 1) x *= eficacia; else for (let e = eficacia; e < 1; e *= 2) x = Math.trunc(x / 2);
      if (reglas >= 5 && quemado && !(reglas >= 6 && id === 263)) x = por(x, 2048);
      x = Math.max(1, por(x, m));
      r.set(x, (r.get(x) || 0) + 1 / 16);
    }
    return r;
  };
  const veces = n => { let m = tirada(pot, true); const otro = n > 1 && id !== 167 && tirada(pot, false); for (let i = 2; i <= n; i++) m = suma(m, otro || tirada(pot * i, false)); return m; };
  if (potencias) return fin(mezcla(potencias.map(([p, w]) => [p ? tirada(p, true) : fijo(0), w])));
  if (id === 167) return fin(veces(3), { golpes: "3 golpes" });
  if (DOBLE.includes(id)) return fin(veces(2), { golpes: "2 golpes" });
  if (VARIOS.includes(id)) return hab === 92 ? fin(veces(5), { golpes: "5 golpes" }) : fin(mezcla((reglas < 5 ? [.375, .375, .125, .125] : [.35, .35, .15, .15]).map((w, i) => [veces(i + 2), w])), { golpes: "De 2 a 5 golpes" });
  return fin(tirada(pot, true));
}

/** De cuánto a cuánto, la media y `tumba`: con cuántos ataques puede caer, con cuántos cae seguro (0: más de seis) y qué probabilidad hay con los primeros. */
function resumen(m, ps, x) {
  const l = [...m.keys()], r = { ...x, min: Math.min(...l), max: Math.max(...l), media: [...m].reduce((s, [n, p]) => s + n * p, 0) };
  if (x.decrece) return { ...r, tumba: r.min >= ps ? [1, 1, 1] : null };
  let desde = 0, suerte = 0;
  for (let n = 1, t = m; n <= 6 && r.max * 6 >= ps; n++, t = suma(t, m)) {
    const p = hasta(t, ps);
    if (!desde && p > .0005) { desde = n; suerte = p; }
    if (p > .9995) return { ...r, tumba: [desde, n, suerte] };
  }
  return { ...r, tumba: desde ? [desde, 0, suerte] : null };
}

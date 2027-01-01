// Lee la partida de HeartGold/SoulSilver en la memoria del emulador. En tests/lector.py hay otro igual en Python:
// si cambias uno, cambia el otro (tests/test_navegador.py comprueba que coinciden).
export const RAM = 0x02000000, TAM = 0x400000;
const FIRMAS = ["POKEMON HG\0\0IPK", "POKEMON SS\0\0IPG"];
const ORDEN = ["0123", "0132", "0213", "0312", "0231", "0321", "1023", "1032", "2013", "3012", "2031", "3021",
  "1203", "1302", "2103", "3102", "2301", "3201", "1230", "1320", "2130", "3120", "2310", "3210"].map(x => [...x].map(Number));
const SIGNOS = { 0x1DE: " ", 0x1: " ", 0x1D2: "%", 0x1A3: "ª", 0x1A4: "º" };
[..."¡¿!?,.…·/‘’“”„«»()♂♀+-*#=&~:;"].forEach((c, i) => SIGNOS[0x1A9 + i] = c);

export class Cerrado extends Error {}

function letra(c) {
  for (const [desde, hasta, base] of [[0x121, 0x12A, 48], [0x12B, 0x144, 65], [0x145, 0x15E, 97], [0x15F, 0x19E, 0xC0]])
    if (desde <= c && c <= hasta) return String.fromCharCode(base + c - desde);
  return SIGNOS[c] || "?";
}

const vista = b => new DataView(b.buffer, b.byteOffset, b.length);
const u16 = (v, a) => v.getUint16(a, true), u32 = (v, a) => v.getUint32(a, true);

export function texto(b) {
  const v = vista(b);
  let r = "";
  for (let i = 0; i < b.length; i += 2) {
    const c = u16(v, i);
    if (c === 0xFFFF) break;
    r += letra(c);
  }
  return r;
}

export function cifrar(b, s) {
  const r = b.slice(), v = vista(r);
  for (let i = 0; i < r.length; i += 2) {
    s = Math.imul(s, 0x41C64E6D) + 0x6073 >>> 0;
    v.setUint16(i, u16(v, i) ^ s >>> 16, true);
  }
  return r;
}

// --- experiencia ---
function expDe(c, n) {
  if (n < 2) return 0;
  const k = n ** 3, d = (a, b) => Math.floor(a / b);
  if (c === 1) return n <= 50 ? d(k * (100 - n), 50) : n <= 68 ? d(k * (150 - n), 100) : n <= 98 ? d(k * d(1911 - 10 * n, 3), 500) : d(k * (160 - n), 100);
  if (c === 2) return n <= 15 ? d(k * (d(n + 1, 3) + 24), 50) : n <= 36 ? d(k * (n + 14), 50) : d(k * (d(n, 2) + 32), 50);
  if (c === 3) return d(6 * k, 5) - 15 * n * n + 100 * n - 140;
  return c === 4 ? d(4 * k, 5) : c === 5 ? d(5 * k, 4) : k;
}
const TABLA = [0, 1, 2, 3, 4, 5].map(c => Array.from({ length: 101 }, (_, n) => expDe(c, n)));
export function nivel(curva, exp) {
  const t = TABLA[curva < 6 ? curva : 0];
  let n = 100;
  while (n > 1 && t[n] > exp) n--;
  return n;
}

/** Tipo de curva de experiencia por especie. `rom` es la ROM entera. */
export function curvas(rom) {
  const v = vista(rom), fnt = u32(v, 0x40), fat = u32(v, 0x48);
  let carpeta = 0xF000, fichero = null;
  const partes = ["a", "0", "0", "2"];
  partes.forEach((parte, n) => {
    let p = fnt + 8 * (carpeta & 0xFFF), i = u16(v, p + 4);
    p = fnt + u32(v, p);
    for (;;) {
      const t = rom[p];
      if (!t) throw Error("La ROM no es de HeartGold");
      const nombre = String.fromCharCode(...rom.subarray(p + 1, p + 1 + (t & 127)));
      p += 1 + (t & 127);
      if (t & 128) {
        if (nombre === parte) { carpeta = u16(v, p); return; }
        p += 2;
      } else {
        if (nombre === parte && n === partes.length - 1) { fichero = rom.subarray(u32(v, fat + 8 * i), u32(v, fat + 8 * i + 4)); return; }
        i++;
      }
    }
  });
  const d = vista(fichero), cuantos = Math.min(u16(d, 0x18), 494);
  let base = 0x10 + u32(d, 0x14);
  base += u32(d, base + 4) + 8;
  return Array.from({ length: cuantos }, (_, i) => fichero[base + u32(d, 0x1C + 8 * i) + 0x13]);
}

/** Los datos, null si el hueco está vacío, o false si no se puede leer. */
export function pokemon(b, curva) {
  const v = vista(b), pid = u32(v, 0), fl = u16(v, 4), suma = u16(v, 6);
  if (!b.subarray(0, 0x88).some(x => x)) return null;
  const c = fl & 2 ? b.slice(8, 0x88) : cifrar(b.subarray(8, 0x88), suma), w = vista(c);
  let s = 0;
  for (let i = 0; i < 128; i += 2) s += u16(w, i);
  if ((s & 0xFFFF) !== suma) return false;
  const [A, B, N, D] = ORDEN[(pid >>> 13 & 31) % 24].map(i => i * 32);
  const especie = u16(w, A), ot = u32(w, A + 4), exp = u32(w, A + 8);
  if (!especie) return null;
  if (especie > 493) return false;
  const iv = u32(w, B + 0x10), seis = [0, 1, 2, 3, 4, 5];
  const r = {
    uid: pid.toString(16).padStart(8, "0") + (especie === 292 ? "s" : ""), especie, mote: texto(c.subarray(N, N + 22)), objeto: u16(w, A + 2), exp,
    amistad: c[A + 0xC], belleza: c[A + 0x17], habilidad: c[A + 0xD], naturaleza: pid % 25, movs: [0, 2, 4, 6].map(i => u16(w, B + i)).filter(m => m),
    ivs: seis.map(i => iv >>> 5 * i & 31), evs: seis.map(i => c[A + 0x10 + i]),
    shiny: (ot >>> 16 ^ ot & 0xFFFF ^ pid >>> 16 ^ pid & 0xFFFF) < 8, huevo: !!(iv >>> 30 & 1),
    genero: c[B + 0x18] >> 1 & 3, forma: c[B + 0x18] >> 3, lugar: u16(w, B + 0x1E), origen: u16(w, B + 0x1C), nivel_captura: c[D + 0x1C] & 127 };
  if (b.length >= 0xEC) {
    const p = vista(fl & 1 ? b.slice(0x88, 0xEC) : cifrar(b.subarray(0x88, 0xEC), pid));
    r.estado = u32(p, 0); r.nivel = p.getUint8(4); r.ps = u16(p, 6); r.ps_max = u16(p, 8);
    if (r.nivel > 100 || r.ps > r.ps_max || r.ps_max > 999) return false;
  } else r.nivel = nivel(curva ? curva[especie] : 0, exp);
  return r;
}

/** Compara de cuatro en cuatro bytes: de uno en uno son decenas de milisegundos con las cajas enteras. */
function iguales(a, b) {
  const x = new Int32Array(a.buffer, a.byteOffset, a.length >> 2), y = new Int32Array(b.buffer, b.byteOffset, b.length >> 2);
  for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return false;
  return true;
}

export class Partida {
  /** `ram()` devuelve los 4 MB de memoria principal de la consola, siempre al acabar un cuadro. */
  constructor(ram, curva) {
    this.ram = ram; this.curva = curva; this.crudas = this.ultimas = this.donde = null; this.vez = 0; this.cada = 1;
    this.mirar();
    const cab = String.fromCharCode(...this.r.subarray(0x3FFE00, 0x3FFE0F));
    if (!FIRMAS.includes(cab) || !this.buscar()) throw new Cerrado();
  }

  mirar() { this.r = this.ram(); this.v = vista(this.r); this.p = new Int32Array(this.r.buffer, this.r.byteOffset, TAM / 4); }

  buscar() {
    for (let i = this.p.indexOf(1); i >= 0; i = this.p.indexOf(1, i + 1)) {
      const a = i * 4 - 16;
      if (this.p[i + 1] !== 0x30 || this.p[i + 2] !== 0x60 || a < 0x23014 || a + 672 > TAM) continue;
      const t = Array.from({ length: 42 }, (_, n) => [0, 4, 8].map(k => u32(this.v, a + 16 * n + k)));
      if (t.every((x, n) => x[0] === n) && t[41][1] === 0x12300) {
        this.tabla = a; this.cruda = this.r.slice(a, a + 28);
        this.b = t.map(x => a - 0x23014 + 0x10 + x[2]);
        return true;
      }
    }
    return false;
  }

  leer(a, n) {
    if (a < 0 || a + n > TAM) throw new Cerrado();
    return this.r.subarray(a, a + n);
  }

  viva() {
    this.mirar();
    return this.cruda.every((x, i) => i >= 12 && i < 16 || x === this.r[this.tabla + i]);
  }

  jugador() {
    const d = this.leer(this.b[1], 0x30), v = vista(d), nombre = texto(d.subarray(4, 20));
    const entrenador = u32(v, 0x14), dinero = u32(v, 0x18), h = u16(v, 0x26), m = d[0x28], s = d[0x29];
    if (!entrenador || !nombre || nombre.length > 7 || nombre.includes("?") || m > 59 || s > 59 || dinero > 999999 || h > 999) return null;
    return { nombre, entrenador, dinero, medallas: d[0x1E] | d[0x23] << 8, tiempo: h * 3600 + m * 60 + s };
  }

  mapa() { return u32(vista(this.leer(this.b[5], 4)), 0); }

  /** Una de las marcas con las que el juego recuerda lo que ya ha pasado. Con `x` la cambia. */
  marca(id, x) {
    const d = this.leer(this.b[4] + MARCAS + (id >> 3), 1), b = 1 << (id & 7);
    if (x !== undefined) d[0] = x ? d[0] | b : d[0] & ~b;
    return !!(d[0] & b);
  }

  bolas() {
    const v = vista(this.leer(this.b[3] + 432 * 4, 24 * 4));
    let n = 0;
    for (let i = 0; i < 96; i += 4) if (u16(v, i)) n += u16(v, i + 2);
    return n;
  }

  equipo(a = this.b[2]) {
    const r = this.leer(a, 8 + 6 * 0xEC), n = u32(vista(r), 4);
    if (n > 6) return null;
    const e = Array.from({ length: n }, (_, i) => pokemon(r.subarray(8 + i * 0xEC, 8 + (i + 1) * 0xEC)));
    return e.every(x => x) ? e : null;
  }

  cajas() {
    const r = this.leer(this.b[41], 0x12300);
    if (!this.crudas || !iguales(this.crudas, r)) {
      const c = [];
      for (let i = 0; i < 18; i++) {
        const m = Array.from({ length: 30 }, (_, j) => pokemon(r.subarray(i * 0x1000 + j * 0x88, i * 0x1000 + (j + 1) * 0x88), this.curva));
        if (m.includes(false)) return this.ultimas;
        c.push({ nombre: texto(r.subarray(0x12008 + i * 40, 0x12008 + i * 40 + 40)), mons: m.filter(x => x) });
      }
      this.crudas = r.slice(); this.ultimas = c;
    }
    return this.ultimas;
  }

  /**
   * El combate se reconoce porque su estructura apunta a las cajas del PC de esta misma partida.
   * Recorrer los 4 MB cuesta: se hace una de cada `cada` veces y, entre medias, se mira donde estaba.
   */
  combate() {
    const antes = this.donde;
    if (this.vez++ % this.cada) {
      if (antes === null) return null;
      const c = this.combateEn(antes);
      if (c) return c;
    }
    this.donde = null;
    const busco = this.b[41] + RAM;
    for (let k = this.p.indexOf(busco); k >= 0; k = this.p.indexOf(busco, k + 1)) {
      const c = this.combateEn(k);
      if (c) { this.donde = k; return c; }
    }
    return null;
  }

  combateEn(k) {
    const dentro = x => RAM <= x && x < RAM + TAM - 0x4000;
    if (this.p[k] !== (this.b[41] + RAM | 0)) return null;
    const i = k * 4 - 0x64;
    if (i < 0 || i + 0x78 > TAM) return null;
    const g = n => u32(this.v, i + n), clase = g(0x2C), puestos = g(0x44), ctx = g(0x30) - RAM;
    if (puestos !== 2 && puestos !== 4 || ![g(0x30), g(0x68), g(0x6C)].every(dentro)) return null;
    const mio = this.equipo(g(0x68) - RAM), rival = this.equipo(g(0x6C) - RAM);
    if (mio?.length && rival?.length) {
      const activos = [];
      for (let n = 0; n < puestos; n += 2) activos.push(u32(this.v, ctx + 0x2D40 + n * 0xC0 + 0x68));
      const enfrente = u16(this.v, ctx + 0x2D40 + 0xC0);
      return { clase, mio, rival, enfrente: enfrente <= 493 ? enfrente : 0, activos: mio.filter(m => activos.includes(parseInt(m.uid.slice(0, 8), 16))) };
    }
    return null;
  }
}

const MARCAS = 0x2E0, EVENTO = 0xA4, ERRANTE = 0x100;        // dónde empiezan las marcas, la que enciende el juego en los combates con un Pokémon fijo del mapa, y los legendarios que van de ruta en ruta
const FUERA = 20;                                     // lecturas seguidas sin combate (un segundo) para dar uno por acabado

/** Convierte lecturas sucesivas en sucesos: encuentro, captura, muerte, Pokémon activo, medalla y vuelta atrás. */
export class Vigilante {
  constructor(partida, memoria) {
    this.p = partida;
    Object.assign(this, { muertos: [], rival: null, previo: null, pendiente: null, usados: [], tiempo: null, antes: null, fuera: FUERA, medallas: null, medallas_previas: null }, memoria);
    this.muertos = new Set(this.muertos); this.usados = new Set(this.usados);
  }

  /** Lo que hay que recordar para seguir en el mismo punto tras un cierre. */
  memoria() {
    const { rival, previo, pendiente, tiempo, antes, fuera, medallas, medallas_previas } = this;
    return { muertos: [...this.muertos], usados: [...this.usados], rival, previo, pendiente, tiempo, antes, fuera, medallas, medallas_previas };
  }

  mirar() {
    const p = this.p, sucesos = [], nada = [null, []], j = p.jugador();
    if (!j) return nada;
    const mapa = p.mapa(), equipo = p.equipo(), c = p.combate();
    if (mapa > 539 || !equipo) return nada;
    if (this.tiempo !== null && j.tiempo < this.tiempo) sucesos.push({ tipo: "atras", mapa, de: this.tiempo, a: j.tiempo });
    this.tiempo = j.tiempo;
    const propios = new Set(equipo.map(m => m.uid));
    // Durante el combate el juego no toca el equipo guardado: ahí siguen los niveles con los que se empezó.
    // La estructura del combate parpadea, así que uno nuevo exige haber estado un rato fuera
    if (c) {
      if (this.fuera >= FUERA || !this.antes) this.antes = equipo.filter(m => !m.huevo).map(({ uid, especie, mote, nivel }) => ({ uid, especie, mote, nivel }));
      this.fuera = 0;
    } else this.fuera = Math.min(this.fuera + 1, FUERA);
    if (this.medallas === null) this.medallas = j.medallas;
    else if (j.medallas !== this.medallas && j.medallas === this.medallas_previas) {      // dos lecturas iguales
      const nuevas = [...Array(16).keys()].filter(i => j.medallas & ~this.medallas & 1 << i);
      if (nuevas.length === 1) sucesos.push({ tipo: "medalla", mapa, medalla: nuevas[0], equipo: this.antes || [] });
      this.medallas = j.medallas;
    }
    this.medallas_previas = j.medallas;
    if (c) {
      const r = c.rival[0], visto = `${r.uid} ${c.clase}`;
      // Dos lecturas iguales seguidas: el juego ya ha terminado de preparar el combate
      if (visto === this.previo && visto !== this.rival) {
        this.rival = visto; this.usados = new Set();
        this.pendiente = c.clase & 1 ? null : [r.uid, mapa];
        sucesos.push({ tipo: "encuentro", mapa, mon: r, bolas: p.bolas(), clase: c.clase, evento: p.marca(EVENTO) || !!(c.clase & ERRANTE) });
      }
      this.previo = visto;
      if (this.rival === visto && !(c.clase & 0x2684)) {        // ni enlace, ni Frente Batalla, ni demostraciones
        for (const m of c.mio) {
          if (!propios.has(m.uid) || m.huevo || !m.ps_max) continue;
          if (!m.ps && !this.muertos.has(m.uid)) {
            this.muertos.add(m.uid);
            sucesos.push({ tipo: "muerte", mapa, mon: m, rival: c.enfrente });
          } else if (m.ps) this.muertos.delete(m.uid);
        }
        for (const m of c.activos)
          if (m.ps && propios.has(m.uid) && !this.usados.has(m.uid)) {
            this.usados.add(m.uid);
            sucesos.push({ tipo: "activo", mapa, uid: m.uid });
          }
      }
    }
    if (this.pendiente) {
      const [u, donde] = this.pendiente;
      if (propios.has(u) || (p.cajas() || []).some(k => k.mons.some(m => m.uid === u))) {
        this.pendiente = null;
        sucesos.push({ tipo: "captura", mapa: donde, uid: u });
      }
    }
    const mismos = c && new Set([...propios, ...c.mio.map(m => m.uid)]).size === propios.size && new Set(c.mio.map(m => m.uid)).size === propios.size;
    return [{ ...j, medallas: this.medallas, mapa, bolas: p.bolas(), en_combate: !!c, equipo: mismos ? c.mio : equipo }, sucesos];
  }
}

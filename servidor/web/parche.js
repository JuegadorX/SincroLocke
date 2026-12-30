// Calcula en tu navegador las diferencias entre la ROM original y la randomizada. Ninguna de las dos sale de tu ordenador.
const B = 32, BITS = 23, VACIO = 0xffffffff;

export function diferencias(a, b) {
  const P = 0x01000193;
  let PB = 1;
  for (let i = 0; i < B; i++) PB = Math.imul(PB, P);
  const casilla = h => Math.imul(h ^ (h >>> 15), 0x9e3779b1) >>> (32 - BITS);
  const tabla = new Uint32Array(1 << BITS).fill(VACIO);
  for (let i = 0; i + B <= a.length; i += B) {
    let h = 0;
    for (let k = 0; k < B; k++) h = (Math.imul(h, P) + a[i + k]) | 0;
    const c = casilla(h);
    if (tabla[c] === VACIO) tabla[c] = i;
  }
  const ops = [], trozos = [];
  let nuevoDesde = 0, copDesde = 0, copN = 0, i = 0, h = 0, listo = false;
  while (i + B <= b.length) {
    if (!listo) { h = 0; for (let k = 0; k < B; k++) h = (Math.imul(h, P) + b[i + k]) | 0; listo = true; }
    const p = tabla[casilla(h)];
    let vale = p !== VACIO;
    for (let k = 0; vale && k < B; k++) vale = a[p + k] === b[i + k];
    if (vale) {
      let ini = i, q = p, fin = i + B, r = p + B;
      while (ini > nuevoDesde && q > 0 && a[q - 1] === b[ini - 1]) { ini--; q--; }
      while (fin < b.length && r < a.length && a[r] === b[fin]) { fin++; r++; }
      ops.push(copDesde, copN, ini - nuevoDesde); trozos.push(b.subarray(nuevoDesde, ini));
      copDesde = q; copN = fin - ini; nuevoDesde = i = fin; listo = false;
    } else {
      if (i + B < b.length) h = (Math.imul(h, P) + b[i + B] - Math.imul(b[i], PB)) | 0;
      i++;
    }
  }
  ops.push(copDesde, copN, b.length - nuevoDesde); trozos.push(b.subarray(nuevoDesde));
  const cab = new DataView(new ArrayBuffer(4 + ops.length * 4));
  cab.setUint32(0, ops.length / 3, true);
  ops.forEach((x, n) => cab.setUint32(4 + n * 4, x, true));
  return [new Uint8Array(cab.buffer), ...trozos];
}

const hex = async d => [...new Uint8Array(await crypto.subtle.digest("SHA-256", d))].map(x => x.toString(16).padStart(2, "0")).join("");

// --- a qué generación corresponden sus estadísticas y movimientos (el randomizador puede actualizarlos) ---
export function fichero(d, ruta) {
  const v = new DataView(d.buffer, d.byteOffset, d.byteLength), fnt = v.getUint32(0x40, true), fat = v.getUint32(0x48, true);
  let carpeta = 0xf000, n = 0;
  const partes = ruta.split("/");
  while (n < partes.length) {
    const e = fnt + 8 * (carpeta & 0xfff);
    let p = fnt + v.getUint32(e, true), i = v.getUint16(e + 4, true), sigue = false;
    for (let t; (t = d[p]);) {
      const nombre = String.fromCharCode(...d.subarray(p + 1, p + 1 + (t & 127)));
      p += 1 + (t & 127);
      if (t & 128) {
        if (nombre === partes[n]) { carpeta = v.getUint16(p, true); sigue = true; break; }
        p += 2;
      } else {
        if (nombre === partes[n] && n === partes.length - 1) return d.subarray(v.getUint32(fat + 8 * i, true), v.getUint32(fat + 8 * i + 4, true));
        i++;
      }
    }
    if (!sigue) throw Error("Falta " + ruta);
    n++;
  }
}

export function piezas(d) {                                  // contenido de un NARC
  const v = new DataView(d.buffer, d.byteOffset, d.byteLength);
  let b = 0x10 + v.getUint32(0x14, true);
  b += v.getUint32(b + 4, true) + 8;
  return i => d.subarray(b + v.getUint32(0x1c + 8 * i, true), b + v.getUint32(0x20 + 8 * i, true));
}

/** 4 a 9, o 0 si las estadísticas base son aleatorias y no son las de ninguna generación. */
export function generacion(rom, G) {
  const mon = piezas(fichero(rom, "a/0/0/2")), mov = piezas(fichero(rom, "a/0/1/1"));
  let mejor = [1e9, 0];
  for (const g of [4, 5, 6, 7, 8, 9]) {
    const c = G.cambios[g] || { stats: {}, potencia: {} };
    let mal = 0, malMov = 0;
    for (let i = 1; i < G.stats.length; i++) if ((c.stats[i] || G.stats[i]).some((x, k) => x !== mon(i)[k])) mal++;
    for (let i = 1; i < G.potencia.length; i++) { const p = mov(i)[3]; if (p > 1 && (c.potencia[i] ?? G.potencia[i]) !== p) malMov++; }
    if (mal <= 5 && mal * 10 + malMov < mejor[0]) mejor = [mal * 10 + malMov, g];
  }
  return mejor[1];
}

const SIGNOS = { 0x1a9: "¡", 0x1aa: "¿", 0x1ab: "!", 0x1ac: "?", 0x1ad: ",", 0x1ae: ".", 0x1af: "…", 0x1b0: "·", 0x1b1: "/", 0x1b2: "‘", 0x1b3: "’", 0x1b4: "“", 0x1b5: "”", 0x1b9: "(", 0x1ba: ")", 0x1bb: "♂", 0x1bc: "♀", 0x1bd: "+", 0x1be: "-", 0x1bf: "*", 0x1c0: "#", 0x1c1: "=", 0x1c2: "&", 0x1c3: "~", 0x1c4: ":", 0x1c5: ";", 0x1d2: "%", 0x1de: " ", 0xe000: " ", 0x25bc: " ", 0x25bd: " " };
const letra = c => SIGNOS[c] ?? (c >= 0x121 && c <= 0x12a ? String.fromCharCode(c - 0xf1) : c >= 0x12b && c <= 0x144 ? String.fromCharCode(c - 0xea) : c >= 0x145 && c <= 0x15e ? String.fromCharCode(c - 0xe4) : c >= 0x15f && c <= 0x19e ? String.fromCharCode(c - 0x9f) : "");
/** Los textos de un fichero de mensajes del juego, en una línea cada uno. */
export function mensajes(d) {
  const v = new DataView(d.buffer, d.byteOffset, d.length), n = v.getUint16(0, true), clave = v.getUint16(2, true);
  return Array.from({ length: n }, (_, i) => {
    const k = (clave * 765 * (i + 1)) & 0xffff, q = k * 0x10001, pos = (v.getUint32(4 + i * 8, true) ^ q) >>> 0, l = (v.getUint32(8 + i * 8, true) ^ q) >>> 0;
    let c = (596947 * (i + 1)) & 0xffff, t = "";
    for (let j = 0; j < l; j++, c = (c + 18749) & 0xffff) t += letra(v.getUint16(pos + j * 2, true) ^ c);
    return t.replace(/ +/g, " ").trim();
  });
}

/** Qué aprende cada especie, `[nivel, movimiento]`; cómo evoluciona, `[método, dato, especie]`; y qué hacen los ataques, `[tipo, categoría, potencia, precisión, PP, probabilidad, texto]`, y las habilidades. */
export function aprende(rom) {
  const mov = piezas(fichero(rom, "a/0/3/3")), evo = piezas(fichero(rom, "a/0/3/4")), lee = d => { const v = new DataView(d.buffer, d.byteOffset, d.length); return Array.from({ length: d.length >> 1 }, (_, i) => v.getUint16(i * 2, true)); };
  const movs = Array.from({ length: 508 }, (_, i) => { const l = i ? lee(mov(i)) : [], fin = l.indexOf(0xffff); return l.slice(0, fin < 0 ? undefined : fin).map(x => [x >> 9, x & 511]).filter(([n, x]) => n && x); });
  const evos = Array.from({ length: 494 }, (_, i) => { const l = i ? lee(evo(i)) : []; return [0, 1, 2, 3, 4, 5, 6].map(k => l.slice(k * 3, k * 3 + 3)).filter(x => x[0]); });
  const ataque = piezas(fichero(rom, "a/0/1/1")), textos = piezas(fichero(rom, "a/0/2/7")), que = mensajes(textos(749));
  const ataques = Array.from({ length: 468 }, (_, i) => { const a = ataque(i); return [a[4], a[2], a[3], a[5], a[6], a[7], i ? que[i] : ""]; });
  return { movs, evos, ataques, habilidades: mensajes(textos(722)) };
}

export async function crearParche(a, b, G) {
  const juego = d => new TextDecoder("latin1").decode(d.subarray(0, 15));
  if (!/^POKEMON (HG|SS)\0\0IP[KG]$/.test(juego(a))) throw Error("La ROM original no parece Pokémon HeartGold ni SoulSilver.");
  if (juego(a) !== juego(b)) throw Error("La ROM randomizada no es del mismo juego que la original.");
  const base = await hex(a), final = await hex(b);
  if (base === final) throw Error("Las dos ROM son idénticas: elige la randomizada en el segundo hueco.");
  const gz = new Blob(diferencias(a, b)).stream().pipeThrough(new CompressionStream("gzip"));
  const parche = new Blob(["SLKP1\n", await new Response(gz).arrayBuffer()]);
  return { base, final, tam: b.length, parche, gen: G ? generacion(b, G) : null, aprende: G ? aprende(b) : null };
}

if (typeof WorkerGlobalScope !== "undefined" && self instanceof WorkerGlobalScope)
  self.onmessage = async e => {
    try {
      const [a, b] = await Promise.all(e.data.map(async f => new Uint8Array(await f.arrayBuffer())));
      self.postMessage({ ok: await crearParche(a, b, await (await fetch("/generaciones.json")).json()) });
    } catch (x) { self.postMessage({ error: x.message }); }
  };

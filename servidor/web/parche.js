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

export async function crearParche(a, b, G) {
  const juego = d => new TextDecoder("latin1").decode(d.subarray(0, 15));
  if (!/^POKEMON (HG|SS)\0\0IP[KG]$/.test(juego(a))) throw Error("La ROM original no parece Pokémon HeartGold ni SoulSilver.");
  if (juego(a) !== juego(b)) throw Error("La ROM randomizada no es del mismo juego que la original.");
  const base = await hex(a), final = await hex(b);
  if (base === final) throw Error("Las dos ROM son idénticas: elige la randomizada en el segundo hueco.");
  const gz = new Blob(diferencias(a, b)).stream().pipeThrough(new CompressionStream("gzip"));
  const parche = new Blob(["SLKP1\n", await new Response(gz).arrayBuffer()]);
  return { base, final, tam: b.length, parche, gen: G ? generacion(b, G) : null };
}

if (typeof WorkerGlobalScope !== "undefined" && self instanceof WorkerGlobalScope)
  self.onmessage = async e => {
    try {
      const [a, b] = await Promise.all(e.data.map(async f => new Uint8Array(await f.arrayBuffer())));
      self.postMessage({ ok: await crearParche(a, b, await (await fetch("/generaciones.json")).json()) });
    } catch (x) { self.postMessage({ error: x.message }); }
  };

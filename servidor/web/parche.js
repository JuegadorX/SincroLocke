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

export async function crearParche(a, b) {
  const juego = d => new TextDecoder("latin1").decode(d.subarray(0, 15));
  if (!/^POKEMON (HG|SS)\0\0IP[KG]$/.test(juego(a))) throw Error("La ROM original no parece Pokémon HeartGold ni SoulSilver.");
  if (juego(a) !== juego(b)) throw Error("La ROM randomizada no es del mismo juego que la original.");
  const base = await hex(a), final = await hex(b);
  if (base === final) throw Error("Las dos ROM son idénticas: elige la randomizada en el segundo hueco.");
  const gz = new Blob(diferencias(a, b)).stream().pipeThrough(new CompressionStream("gzip"));
  const parche = new Blob(["SLKP1\n", await new Response(gz).arrayBuffer()]);
  return { base, final, tam: b.length, parche };
}

if (typeof WorkerGlobalScope !== "undefined" && self instanceof WorkerGlobalScope)
  self.onmessage = async e => {
    try {
      const [a, b] = await Promise.all(e.data.map(async f => new Uint8Array(await f.arrayBuffer())));
      self.postMessage({ ok: await crearParche(a, b) });
    } catch (x) { self.postMessage({ error: x.message }); }
  };

// Aplica el parche del locke sobre la ROM original del jugador, en segundo plano. Lo mismo que cliente/parche.py.
import { guardarRom } from "./almacen.js";
import { pedir } from "./red.js";

const MAGIA = "SLKP1\n";
const huella = async d => [...new Uint8Array(await crypto.subtle.digest("SHA-256", d))].map(x => x.toString(16).padStart(2, "0")).join("");
const danado = () => Error("El parche del locke está dañado.");

export async function descomprimir(d, maximo) {
  const lector = new Blob([d]).stream().pipeThrough(new DecompressionStream("gzip")).getReader(), trozos = [];
  let n = 0;
  try {
    for (;;) {
      const { done, value } = await lector.read();
      if (done) break;
      if ((n += value.length) > maximo) { await lector.cancel(); throw 0; }
      trozos.push(value);
    }
  } catch { throw danado(); }
  const r = new Uint8Array(n);
  let a = 0;
  for (const t of trozos) { r.set(t, a); a += t.length; }
  return r;
}

export async function aplicar(base, parche, tam) {
  if (String.fromCharCode(...parche.subarray(0, 6)) !== MAGIA || !(tam > 0 && tam <= 512 * 2 ** 20)) throw danado();
  const d = await descomprimir(parche.subarray(6), tam + 64 * 2 ** 20);
  if (d.length < 4) throw danado();
  const v = new DataView(d.buffer), n = v.getUint32(0, true);
  let lit = 4 + 12 * n, a = 0;
  if (lit > d.length) throw danado();
  const r = new Uint8Array(tam);
  for (let i = 0; i < n; i++) {
    const [desde, copiar, nuevos] = [4, 8, 12].map(k => v.getUint32(i * 12 + k, true));
    if (desde + copiar > base.length || lit + nuevos > d.length || a + copiar + nuevos > tam) throw danado();
    r.set(base.subarray(desde, desde + copiar), a);
    r.set(d.subarray(lit, lit + nuevos), a + copiar);
    a += copiar + nuevos; lit += nuevos;
  }
  if (a !== tam) throw danado();
  return r;
}

async function preparar({ fichero, locke, clave, token }, avisa) {
  avisa("Comprobando tu HeartGold…");
  if (fichero.size > 512 * 2 ** 20) throw Error("Ese archivo no es una ROM de HeartGold.");
  let base = new Uint8Array(await fichero.arrayBuffer());
  if (await huella(base) !== locke.base_sha)
    throw Error("Esa ROM no es la misma que la del administrador. Tiene que ser la misma edición e idioma, sin modificar y sin comprimir (.nds, no .zip).");
  avisa("Descargando tu parche…");
  const parche = await pedir(`/lockes/${locke.id}/parche`, { token, binario: true });
  if (await huella(parche) !== locke.parche_sha) throw Error("El parche ha llegado dañado. Prueba otra vez.");
  avisa("Preparando el juego…");
  const rom = await aplicar(base, parche, locke.final_tam);
  base = null;
  if (await huella(rom) !== locke.final_sha) throw Error("La ROM resultante no coincide con la del locke.");
  await guardarRom(clave, locke.final_sha, rom, x => avisa(`Guardando en este dispositivo… ${Math.round(x * 100)} %`));
}

if (globalThis.WorkerGlobalScope)
  onmessage = e => preparar(e.data, texto => postMessage({ texto })).then(() => postMessage({ ok: true }), x => postMessage({ error: x.message || "No se ha podido preparar la ROM." }));

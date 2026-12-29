// Lo que la app guarda en el dispositivo (IndexedDB): sesión, ROM a trozos, partida y sucesos sin enviar.
let abierta = null;
const base = () => abierta ||= new Promise((si, no) => {
  const p = indexedDB.open("sincrolocke", 1);
  p.onupgradeneeded = () => { p.result.createObjectStore("varios"); p.result.createObjectStore("rom"); };
  p.onsuccess = () => {
    p.result.onclose = p.result.onversionchange = () => { p.result.close(); abierta = null; };      // iOS la cierra a veces en segundo plano
    si(p.result);
  };
  p.onerror = p.onblocked = () => { abierta = null; no(Error("El navegador no deja guardar datos. Cierra otras pestañas de Sincrolocke y prueba otra vez.")); };
});

async function hacer(almacen, modo, f, otra = true) {
  let t;
  try { t = (await base()).transaction(almacen, modo); }
  catch (e) { abierta = null; if (otra) return hacer(almacen, modo, f, false); throw e; }
  return new Promise((si, no) => {
    const r = f(t.objectStore(almacen));
    t.oncomplete = () => si(r?.result);
    t.onabort = t.onerror = () => no(t.error?.name === "QuotaExceededError" ? Error("No queda sitio en el dispositivo. Libera unos 300 MB y prueba otra vez.") : t.error || Error("No se han podido guardar los datos."));
  });
}

export const leer = k => hacer("varios", "readonly", s => s.get(k));
export const poner = (k, v) => hacer("varios", "readwrite", s => s.put(v, k));
export const borrar = k => hacer("varios", "readwrite", s => s.delete(k));

const TROZO = 4 * 2 ** 20;
export async function guardarRom(clave, sha, d, avisa) {
  await borrarRom(clave);
  const trozos = Math.ceil(d.length / TROZO);
  for (let i = 0; i < trozos; i++) {
    await hacer("rom", "readwrite", s => s.put(d.slice(i * TROZO, (i + 1) * TROZO), [clave, i]));
    avisa((i + 1) / trozos);
  }
  await poner("rom/" + clave, { sha, tam: d.length, trozos });
}
export async function borrarRom(clave) {
  await borrar("rom/" + clave);
  await hacer("rom", "readwrite", s => s.delete(IDBKeyRange.bound([clave, 0], [clave, 1e6])));
}
/** Llama a `pon(trozo, posición)` con la ROM entera, sin tenerla dos veces en memoria. */
export async function cargarRom(clave, ficha, pon) {
  for (let i = 0, a = 0; i < ficha.trozos; i++) {
    const t = await hacer("rom", "readonly", s => s.get([clave, i]));
    if (!t || a + t.length > ficha.tam) throw Error("falta la ROM");
    pon(t, a);
    if ((a += t.length) === ficha.tam) return;
  }
  throw Error("falta la ROM");
}

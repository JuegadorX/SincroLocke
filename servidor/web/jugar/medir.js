// Por qué no acelera un dispositivo: mide el procesador en el hilo del juego y en otro aparte. Sin salir de aquí: lo copia el jugador si quiere.
const TRAMO = 50;

/** Vueltas por microsegundo de una cuenta que solo depende de la velocidad del procesador, en tramos de 50 ms. */
async function cuenta(ms, respira) {
  const r = [], fin = performance.now() + ms;
  let x = 1;
  while (performance.now() < fin) {
    const t = performance.now();
    let n = 0;
    while (performance.now() - t < TRAMO) { for (let i = 0; i < 20000; i++) x = Math.imul(x, 1664525) + 1013904223 | 0; n += 20000; }
    r.push(n / (performance.now() - t) / 1000);
    if (respira) await respira();
  }
  return { r, x };                                    // `x` sale para que no se ahorren la cuenta
}

/** El primer tramo, y la mitad de los de la segunda parte: si sube mucho, el procesador iba frenado hasta que se le ha exigido. */
export function resume(r) {
  const fin = r.slice(r.length >> 1).sort((a, b) => a - b);
  return { arranque: Math.round(r[0]), sostenido: Math.round(fin[fin.length >> 1]) };
}

export async function medir(juego) {
  const canal = new MessageChannel(), respira = () => new Promise(si => { canal.port1.onmessage = si; canal.port2.postMessage(0); });
  const aqui = resume((await cuenta(2000, respira)).r);
  canal.port1.close();
  const aparte = await new Promise(si => {
    const w = new Worker(new URL("./medir.js", import.meta.url), { type: "module" });
    const fin = x => { w.terminate(); si(x); };
    w.onmessage = e => fin(resume(e.data)); w.onerror = () => fin(null);
    setTimeout(() => fin(null), 8000);
    w.postMessage(2000);
  });
  const hz = await new Promise(si => {
    let n = 0, t0 = 0;
    const f = t => { t0 ||= t; if (t - t0 >= 600) si(Math.round(n * 1000 / (t - t0))); else { n++; requestAnimationFrame(f); } };
    requestAnimationFrame(f);
  });
  const par = x => x ? `${x.arranque} → ${x.sostenido}` : "no se puede";
  return [
    juego.rinde(true),
    `Procesador, hilo del juego: ${par(aqui)}`,
    `Procesador, hilo aparte: ${par(aparte)}`,
    `Pantalla: ${hz} Hz. Núcleos: ${navigator.hardwareConcurrency || "?"}. Memoria: ${navigator.deviceMemory || "?"} GB`,
    navigator.userAgent,
  ].join("\n");
}

if (typeof WorkerGlobalScope !== "undefined" && self instanceof WorkerGlobalScope) self.onmessage = async e => self.postMessage((await cuenta(e.data)).r);

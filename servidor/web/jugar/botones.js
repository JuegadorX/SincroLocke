// Configurador de botones: teclado, mando y colocación de los botones en pantalla. Se guarda en este dispositivo.
import { leer, poner } from "./almacen.js";

export const BOTONES = [["A", "A"], ["B", "B"], ["X", "X"], ["Y", "Y"], ["L", "L"], ["R", "R"], ["Start", "Start"], ["Select", "Select"], ["arr", "Arriba"], ["aba", "Abajo"], ["izq", "Izquierda"], ["der", "Derecha"], ["rapido", "Acelerar"]];
const FABRICA = {
  teclas: { A: ["KeyX", "X"], B: ["KeyZ", "Z"], X: ["KeyS", "S"], Y: ["KeyA", "A"], L: ["KeyQ", "Q"], R: ["KeyW", "W"], Start: ["Enter", "Intro"], Select: ["Backspace", "Retroceso"],
    arr: ["ArrowUp", "↑"], aba: ["ArrowDown", "↓"], izq: ["ArrowLeft", "←"], der: ["ArrowRight", "→"], rapido: ["Space", "Espacio"] },
  mando: { A: 1, B: 0, X: 3, Y: 2, L: 4, R: 5, Start: 9, Select: 8, arr: 12, aba: 13, izq: 14, der: 15, rapido: 7 },
  sitio: { vertical: {}, horizontal: {} }, volumen: 100, ocultos: false,        // ocultos: sin botones en la pantalla, para jugar con mando
};
const NOMBRES = { " ": "Espacio", Enter: "Intro", Backspace: "Retroceso", ArrowUp: "↑", ArrowDown: "↓", ArrowLeft: "←", ArrowRight: "→", Shift: "Mayús", Control: "Ctrl", Tab: "Tabulador", Delete: "Supr", CapsLock: "Bloq Mayús" };
const nombreTecla = e => NOMBRES[e.key] || (e.key.length === 1 ? e.key.toUpperCase() : e.key);
const orientacion = () => innerWidth > innerHeight ? "horizontal" : "vertical";
const copia = x => JSON.parse(JSON.stringify(x));

export let ajustes = copia(FABRICA);
export async function cargarBotones() {
  const a = await leer("botones").catch(() => null);
  if (a) ajustes = { teclas: { ...FABRICA.teclas, ...a.teclas }, mando: { ...FABRICA.mando, ...a.mando }, sitio: { ...copia(FABRICA.sitio), ...a.sitio }, volumen: a.volumen ?? 100, ocultos: !!a.ocultos };
}
export const guardar = () => poner("botones", copia(ajustes));
export const resumenTeclado = () => ["arr", "aba", "izq", "der"].map(b => ajustes.teclas[b]?.[1] || "—").join(" ") + " para moverte, " +
  [...BOTONES.slice(0, 8), BOTONES.at(-1)].map(([b, n]) => `${n} = ${ajustes.teclas[b]?.[1] || "—"}`).join(", ") + ".";

/** Panel con la tabla de teclado y mando. `cerrar` se llama al terminar. */
export function panelBotones(h, { cerrar, colocar }) {
  let captura = null;
  const nota = h("p.suave", { role: "status" }, "Pulsa una casilla y después la tecla o el botón del mando que quieras.");
  const celdas = [];
  const pintar = () => celdas.forEach(({ e, tipo, b }) => {
    const v = ajustes[tipo][b], esta = captura?.tipo === tipo && captura.b === b;
    e.textContent = esta ? "Pulsa…" : tipo === "teclas" ? v?.[1] || "—" : v === null || v === undefined ? "—" : `Botón ${v + 1}`;
    e.classList.toggle("esperando", esta);
  });
  const asigna = (tipo, valor, igual) => {
    const { b } = captura, otro = Object.keys(ajustes[tipo]).find(k => k !== b && ajustes[tipo][k] !== null && igual(ajustes[tipo][k]));
    if (otro) ajustes[tipo][otro] = ajustes[tipo][b];       // se intercambian: ningún botón se queda sin nada
    ajustes[tipo][b] = valor;
    nota.textContent = otro ? `Cambiado con ${BOTONES.find(x => x[0] === otro)[1]}, que lo estaba usando.` : "Guardado.";
    captura = null; pintar();
    guardar().catch(e => nota.textContent = e.message);
  };
  const corte = new AbortController();
  addEventListener("keydown", e => {
    if (!captura) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if (e.code === "Escape") { captura = null; nota.textContent = "Sin cambios."; return pintar(); }
    if (captura.tipo === "teclas" && !e.repeat && e.code) asigna("teclas", [e.code, nombreTecla(e)], v => v[0] === e.code);
  }, { capture: true, signal: corte.signal });
  const mandos = () => [...navigator.getGamepads?.() || []].filter(Boolean);
  const mirar = () => {
    if (corte.signal.aborted) return;
    requestAnimationFrame(mirar);
    if (captura?.tipo !== "mando") return;
    const i = mandos().map(m => m.buttons.findIndex(b => b.pressed)).find(x => x >= 0) ?? -1;
    if (i < 0) captura.libre = true;                        // primero hay que soltar lo que estuviera pulsado
    else if (captura.libre) asigna("mando", i, v => v === i);
  };
  mirar();
  const celda = (tipo, b, n) => {
    const e = h("button", { "aria-label": `${n}, ${tipo === "teclas" ? "teclado" : "mando"}`, onclick: () => {
      captura = { tipo, b, libre: false };
      nota.textContent = tipo === "teclas" ? "Pulsa la tecla. Esc para dejarlo como estaba." : mandos().length ? "Pulsa el botón del mando." : "Conecta el mando y pulsa cualquiera de sus botones para que aparezca.";
      pintar();
    } });
    celdas.push({ e, tipo, b });
    return e;
  };
  const p = h("section.panel.botonera", {}, h("h2", {}, "Botones"), nota,
    h("div.asignar", {}, h("small", {}, "Consola"), h("small", {}, "Teclado"), h("small", {}, "Mando"), BOTONES.map(([b, n]) => [h("b", {}, n), celda("teclas", b, n), celda("mando", b, n)])),
    colocar && h("button", { onclick: () => { corte.abort(); colocar(); } }, "Colocar los botones de la pantalla"),
    h("button", { onclick: () => { captura = null; Object.assign(ajustes, { teclas: copia(FABRICA.teclas), mando: copia(FABRICA.mando) }); pintar(); guardar().then(() => nota.textContent = "Teclado y mando como al principio."); } }, "Volver a los de fábrica"),
    h("button.principal", { onclick: () => { corte.abort(); cerrar(); } }, "Listo"));
  pintar();
  return p;
}

const GRUPOS = [".l", ".r", ".cruceta", ".rombo", ".centro"];
/** Pone cada grupo donde lo dejó el jugador, sin que se salga de la pantalla. El sitio se guarda en partes del ancho y del alto. */
export function aplicarSitio(zona) {
  const s = ajustes.sitio[orientacion()] || {};
  for (const g of GRUPOS) {
    const e = zona.querySelector(g), v = s[g];
    e.style.transform = "";
    if (!v) continue;
    const r = e.getBoundingClientRect();
    if (!r.width) continue;
    const w = r.width * v.e / 2, a = r.height * v.e / 2, cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const x = Math.max(w + 6, Math.min(innerWidth - w - 6, cx + v.x * innerWidth)), y = Math.max(a + 6, Math.min(innerHeight - a - 6, cy + v.y * innerHeight));
    e.style.transform = `translate(${x - cx}px, ${y - cy}px) scale(${v.e})`;
  }
}

/** Modo de colocar: se arrastra cada grupo y se cambia su tamaño. */
export function colocarBotones(h, zona, cerrar) {
  const corte = new AbortController(), o = { signal: corte.signal, capture: true, passive: false };
  let elegido = null, dedo = null;
  const sitio = () => ajustes.sitio[orientacion()] ||= {};
  const tam = h("input", { type: "range", min: 60, max: 160, step: 5, value: 100, disabled: true, "aria-label": "Tamaño", oninput: () => { if (elegido) { de(elegido).e = tam.value / 100; aplicarSitio(zona); } } });
  const de = g => sitio()[g] ||= { x: 0, y: 0, e: 1 };
  const elige = g => {
    elegido = g; tam.disabled = !g; tam.value = g ? (sitio()[g]?.e || 1) * 100 : 100;
    for (const x of GRUPOS) zona.querySelector(x).classList.toggle("elegido", x === g);
  };
  const barra = h("div.barra.panel", {}, h("p", {}, "Arrastra los botones donde quieras. Toca un grupo para cambiar su tamaño."), h("label", {}, "Tamaño", tam),
    h("div.fila", {}, h("button", { onclick: () => { ajustes.sitio[orientacion()] = {}; elige(null); aplicarSitio(zona); } }, "Como al principio"),
      h("button.principal", { onclick: async () => { corte.abort(); elige(null); zona.classList.remove("colocando"); barra.remove(); await guardar().catch(() => {}); cerrar(); } }, "Listo")));
  zona.classList.add("colocando");
  zona.addEventListener("pointerdown", e => {
    e.preventDefault(); e.stopImmediatePropagation();
    const g = GRUPOS.find(x => e.target.closest(x));
    if (!g || dedo) return;
    elige(g);
    dedo = { id: e.pointerId, g, x: e.clientX, y: e.clientY, ...{ x0: de(g).x, y0: de(g).y } };
  }, o);
  addEventListener("pointermove", e => {
    if (dedo?.id !== e.pointerId) return;
    const v = de(dedo.g);
    v.x = dedo.x0 + (e.clientX - dedo.x) / innerWidth; v.y = dedo.y0 + (e.clientY - dedo.y) / innerHeight;
    aplicarSitio(zona);
  }, o);
  for (const t of ["pointerup", "pointercancel"]) addEventListener(t, e => { if (dedo?.id === e.pointerId) dedo = null; }, o);
  addEventListener("resize", () => elige(null), o);
  return barra;
}

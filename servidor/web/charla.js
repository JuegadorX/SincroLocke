// El chat de un locke: la lista, la caja para escribir y las sugerencias al poner una @. Lo usan la vista del locke y el menú del juego.
// Todo el texto que viene de fuera se pinta con nodos de texto, nunca como HTML.
import { esPara, sugerencias, trozos } from "/menciones.js";

export const cuando = t => new Date(t * 1000).toLocaleString("es-ES", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** `manda(datos)`: escribe o borra en el servidor y vuelve a pintar. `admin`: puede borrar los de todos. `alLeer(id)`: hasta qué mensaje se ha visto. `alMencion(mensaje)`: acaba de llegar uno para él. */
export function charla({ h, manda, admin = false, alLeer = () => {}, alMencion = () => {} }) {
  let datos = null, puestos = null, elegida = 0;
  const lista = h("ul.chat", { "aria-live": "polite", "aria-label": "Mensajes" }, h("li.suave", {}, "Cargando…")), error = h("p.error", { role: "alert" }), sugiere = h("div.sugiere", { role: "listbox", "aria-label": "Mencionar a", hidden: true });
  const escribe = h("input", { maxLength: 400, placeholder: "Mensaje o @alguien", "aria-label": "Mensaje", autocomplete: "off", enterKeyHint: "send" });
  const prueba = async d => { error.textContent = ""; try { await manda(d); return true; } catch (e) { error.textContent = e.message; } };
  const nodo = h("section.panel.charla", {}, h("h2", {}, "Chat"), lista, h("form.fila.escribir", { onsubmit: async ev => {
    ev.preventDefault();
    const t = escribe.value.trim(), b = ev.target.lastChild;
    if (!t || b.disabled) return;
    b.disabled = true;
    if (await prueba({ texto: t })) { escribe.value = ""; alFinal(); }
    b.disabled = false;
  } }, escribe, h("button.principal", { type: "submit" }, "Enviar")), sugiere, error);

  /** Se abre por el último mensaje y se queda ahí, salvo que se suba a leer los de antes. Al pintarlo aún puede no estar en la página: se coloca en cuanto ocupa sitio, y cada vez que cambia de tamaño. */
  let abajo = true;
  const alFinal = () => { abajo = true; lista.scrollTop = lista.scrollHeight; };
  lista.addEventListener("scroll", () => { if (lista.clientHeight) abajo = lista.scrollHeight - lista.scrollTop - lista.clientHeight < 40; });
  new ResizeObserver(() => { if (abajo && lista.clientHeight) alFinal(); }).observe(lista);

  const gente = () => [...new Set([...datos.jugadores, ...datos.mensajes.map(m => ({ id: m.usuario, nombre: m.nombre }))].filter(j => j.id !== datos.yo).map(j => j.nombre))];
  const miNombre = () => (datos.jugadores.find(j => j.id === datos.yo) || datos.mensajes.find(m => m.usuario === datos.yo))?.nombre;
  const color = u => ".j" + (datos.jugadores.find(j => j.id === u)?.color ?? 0);

  /** Al escribir una @ salen los nombres: se tocan, o se eligen con las flechas y Tab o Intro. */
  function sugerir() {
    const s = datos && sugerencias(escribe.value.slice(0, escribe.selectionStart), gente());
    sugiere.hidden = !s?.valen.length;
    sugiere.replaceChildren(...(s?.valen || []).map((n, i) => h("button", { type: "button", role: "option", "aria-selected": String(i === elegida), onpointerdown: ev => ev.preventDefault(), onclick: () => completa(s, n) }, "@" + n, (n === "everyone" || n === "all") && h("small", {}, " a todos"))));
    return s;
  }
  function completa({ desde, escrito }, n) {
    escribe.setRangeText(n + " ", desde, desde + escrito.length, "end");
    elegida = 0; sugiere.hidden = true; escribe.focus();
  }
  escribe.addEventListener("input", () => { elegida = 0; sugerir(); });
  escribe.addEventListener("blur", () => sugiere.hidden = true);
  escribe.addEventListener("keydown", ev => {
    if (sugiere.hidden) return;
    const s = sugerir(), n = s?.valen.length;
    if (!n) return;
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") { elegida = (elegida + (ev.key === "ArrowDown" ? 1 : n - 1)) % n; sugerir(); }
    else if (ev.key === "Escape") sugiere.hidden = true;
    else if (ev.key === "Tab" || ev.key === "Enter" && s.valen[elegida].toLowerCase() !== s.escrito.toLowerCase()) completa(s, s.valen[elegida]);
    else return;
    ev.preventDefault();
  });

  /** `d`: { yo, jugadores, mensajes }, tal como los da el servidor. */
  function pintar(d) {
    datos = d;
    const clave = datos.mensajes.map(m => m.id).join();
    alLeer(datos.mensajes.at(-1)?.id || 0);
    if (clave === puestos) return;                     // sin tocar nada si no hay novedades: no se pierde por dónde ibas leyendo
    const ya = Number(puestos?.split(",").at(-1)), yo = miNombre(), nombres = [...gente(), yo].filter(Boolean), partes = new Map(datos.mensajes.map(m => [m, trozos(m.texto, nombres)])), paraMi = m => m.usuario !== datos.yo && esPara(partes.get(m), yo);
    if (puestos !== null) { const m = datos.mensajes.findLast(m => m.id > ya && paraMi(m)); if (m) alMencion(m); }
    puestos = clave;
    lista.replaceChildren(...(datos.mensajes.length ? datos.mensajes.map(m => h("li" + (m.usuario === datos.yo ? ".mio" : paraMi(m) ? ".para-mi" : ""), {}, h("div", {}, h("b" + color(m.usuario), {}, m.nombre), " ", h("small.num", {}, cuando(m.momento)),
      (admin || m.usuario === datos.yo) && h("button.liso", { "aria-label": `Borrar el mensaje de ${m.nombre}`, onclick: () => confirm("¿Borrar este mensaje?") && prueba({ borrar: m.id }) }, "Borrar")), h("p", {}, partes.get(m).map(([t, a]) => a ? h("b.arroba", {}, t) : t))))
      : [h("li.suave", {}, "Aún no hay mensajes. Escribe el primero.")]));
    if (abajo) alFinal();
  }
  return { nodo, lista, pintar, alFinal, vacio: () => puestos === null, falla: m => { lista.replaceChildren(h("li.suave", {}, m)); } };
}

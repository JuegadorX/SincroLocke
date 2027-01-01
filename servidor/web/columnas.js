// A quién se ve en la tabla de rutas y en qué orden. Cada uno lo elige en su dispositivo.

/** `pref`: { orden: [ids], ocultos: [ids] }. Quien no esté en `orden`, como los que entran después, va al final y se ve. */
export function columnas(jugadores, pref) {
  const sitio = j => { const i = pref.orden.indexOf(j.id); return i < 0 ? Infinity : i; };
  const todos = jugadores.map((j, i) => [j, sitio(j), i]).sort((a, b) => a[1] === b[1] ? a[2] - b[2] : a[1] - b[1]).map(x => x[0]);
  const vistos = todos.filter(j => !pref.ocultos.includes(j.id));
  return { todos, vistos: vistos.length ? vistos : todos };
}

const clave = id => "columnas/" + id;
const ids = l => Array.isArray(l) ? l.filter(Number.isInteger) : [];
export function leerColumnas(id) {
  let p = null;
  try { p = JSON.parse(localStorage.getItem(clave(id))); } catch { /* sin almacenamiento, como vienen */ }
  return { orden: ids(p?.orden), ocultos: ids(p?.ocultos) };
}
function guardar(id, p) { try { p.orden.length || p.ocultos.length ? localStorage.setItem(clave(id), JSON.stringify(p)) : localStorage.removeItem(clave(id)); } catch { /* valdrá hasta recargar */ } }

/** La lista para elegir: se marca a quién se ve y se arrastra, o se usan las flechas, para ordenar. `pref` se cambia aquí mismo. */
export function elegirColumnas({ h, id, chapa, jugadores, pref, alCambiar }) {
  const lista = h("ul.columnas"), fuera = h("button", { onclick: () => { pref.orden = []; pref.ocultos = []; cambia(); pinta(); } }, "Como venía");
  const cambia = () => { guardar(id, pref); alCambiar(); repasa(); };
  /** Al menos uno tiene que verse, y las flechas de los extremos no llevan a ningún sitio. */
  const repasa = () => {
    const filas = [...lista.children], casillas = filas.map(f => f.querySelector("input")), marcadas = casillas.filter(c => c.checked);
    casillas.forEach(c => c.disabled = marcadas.length === 1 && c.checked);
    filas.forEach((f, i) => { const [sube, baja] = f.querySelectorAll("button"); sube.disabled = i === 0; baja.disabled = i === filas.length - 1; });
    fuera.disabled = !pref.orden.length && !pref.ocultos.length;
  };
  const apunta = () => { pref.orden = [...lista.children].map(f => +f.dataset.id); cambia(); };
  const fila = j => {
    const li = h("li", {}), mueve = d => { const otro = d < 0 ? li.previousElementSibling : li.nextElementSibling; if (!otro) return false; d < 0 ? li.after(otro) : li.before(otro); return true; };
    li.dataset.id = j.id;
    const flecha = (d, t, palabra) => h("button.liso", { "aria-label": `${palabra} a ${j.nombre}`, onclick: ev => { if (mueve(d)) apunta(); if (ev.target.disabled) ev.target.parentNode.querySelector("button:not(:disabled)")?.focus(); } }, t);
    // Se mueven los vecinos y no la fila que se arrastra: si saliera de la página, aunque sea un instante, se soltaría del dedo
    const asa = h("span.asa", { "aria-hidden": "true", title: "Arrastra para ordenar", onpointerdown: ev => { ev.preventDefault(); asa.setPointerCapture(ev.pointerId); li.classList.add("llevada"); },
      onpointermove: ev => {
        if (!asa.hasPointerCapture(ev.pointerId)) return;
        for (const d of [-1, 1]) for (;;) {
          const r = (d < 0 ? li.previousElementSibling : li.nextElementSibling)?.getBoundingClientRect();
          if (!r || (d < 0 ? ev.clientY > r.top + r.height / 2 : ev.clientY < r.top + r.height / 2)) break;
          mueve(d);
        }
      },
      onlostpointercapture: () => { li.classList.remove("llevada"); if ([...lista.children].some((f, i) => +f.dataset.id !== columnas(jugadores(), pref).todos[i]?.id)) apunta(); } }, "⠿");
    li.append(asa, h("label.casilla", {}, h("input", { type: "checkbox", checked: !pref.ocultos.includes(j.id), onchange: ev => { pref.ocultos = pref.ocultos.filter(x => x !== j.id); if (!ev.target.checked) pref.ocultos.push(j.id); cambia(); } }), chapa(j)),
      flecha(-1, "↑", "Subir"), flecha(1, "↓", "Bajar"));
    return li;
  };
  const pinta = () => { lista.replaceChildren(...columnas(jugadores(), pref).todos.map(fila)); repasa(); };
  pinta();
  return { lista, fuera };
}

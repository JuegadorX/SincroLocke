// Ver en directo la pantalla de quienes juegan, hasta cuatro a la vez. Cada una pide sus imágenes de una en una: si la conexión va justa hay menos, pero sin retraso acumulado.
const espera = ms => new Promise(si => setTimeout(si, ms));
const MAXIMO = 4;                                      // el navegador no deja tener muchas más conexiones a la vez
const RITMO = 70;                                      // con varias, ms entre imágenes por cada pantalla abierta: que entre todas no pidan mucho más que una sola

/** `alCambiar(cuántas)`: se ha abierto o cerrado alguna. */
export function visor(h, { id, cabeceras, alCambiar = () => {} }) {
  const abiertas = new Map(), gente = h("div.gente"), tumbada = matchMedia("(orientation: landscape)");
  const sala = h("div.sala"), cine = h("dialog.cine", { onclose: () => cine.open || sale() }, sala), nodo = h("section.panel.directo", { hidden: true, "aria-label": "En directo" }, gente, cine);
  let grande = null;                                   // la que se ve a pantalla completa

  /** Las dos pantallas van una encima de otra; a pantalla completa y con el aparato tumbado, una al lado de la otra. */
  function pintar(v) {
    const lado = v === grande && tumbada.matches, [w, a] = lado ? [512, 192] : [256, 384];
    if (v.lienzo.width !== w) { v.lienzo.width = w; v.lienzo.height = a; }
    if (!v.foto) return;
    const p = v.lienzo.getContext("2d", { alpha: false }), s = v.foto.width, m = v.foto.height / 2;
    for (const i of [0, 1]) p.drawImage(v.foto, 0, m * i, s, m, lado ? 256 * i : 0, lado ? 0 : 192 * i, 256, 192);
  }
  const gira = () => grande && pintar(grande), sinCompleta = () => { if (!document.fullscreenElement) fuera(); };
  const fuera = () => { cine.close(); sale(); };         // sin esperar al aviso de cierre: se puede volver a abrir al instante
  function entra(v) {
    grande = v; pintar(v);
    sala.replaceChildren(h("div.fila.entre", {}, h("b", {}, v.nombre), v.estado, h("button", { onclick: fuera }, "Salir")), v.lienzo);
    cine.showModal();
    tumbada.addEventListener("change", gira); document.addEventListener("fullscreenchange", sinCompleta);
    sala.requestFullscreen?.().catch(() => {});        // en el iPhone no se puede: se queda ocupando toda la ventana
  }
  function sale() {
    const v = grande;
    if (!v) return;
    grande = null;
    tumbada.removeEventListener("change", gira); document.removeEventListener("fullscreenchange", sinCompleta);
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    v.cabeza.after(v.lienzo, v.estado); pintar(v);
  }

  function cerrar(usuario) {
    for (const v of usuario === undefined ? [...abiertas.values()] : [abiertas.get(usuario)].filter(Boolean)) {
      if (v === grande) fuera();
      v.fin = true; v.corte?.abort(); v.foto?.close(); v.foto = null; v.caja.remove(); abiertas.delete(v.id);
    }
    nodo.hidden = !abiertas.size; alCambiar(abiertas.size);
  }

  async function abrir({ id: usuario, nombre }) {
    if (abiertas.has(usuario) || abiertas.size >= MAXIMO) return;
    const v = { id: usuario, nombre, n: 0, fin: false, lienzo: h("canvas", { width: 256, height: 384, "aria-label": `Pantalla de ${nombre}`, ondblclick: () => v !== grande && entra(v) }), estado: h("p.suave", { role: "status" }, "Conectando…") };
    v.cabeza = h("div.fila.entre", {}, h("h2", { title: nombre }, nombre), h("button.liso", { "aria-label": `Dejar de ver a ${nombre}`, title: "Cerrar", onclick: () => cerrar(usuario) }, "✕"));
    v.caja = h("div.emision", {}, v.cabeza, v.lienzo, v.estado, h("button", { onclick: () => entra(v) }, "Pantalla completa"));
    v.lienzo.getContext("2d", { alpha: false });
    abiertas.set(usuario, v); gente.append(v.caja); nodo.hidden = false;
    alCambiar(abiertas.size);
    nodo.scrollIntoView({ block: abiertas.size > 1 ? "nearest" : "start", behavior: "smooth" });
    const dice = t => { if (v.estado.textContent !== t) v.estado.textContent = t; };
    while (!v.fin) {
      if (document.hidden || (grande && grande !== v)) { await espera(300); continue; }
      const c = v.corte = new AbortController(), tope = setTimeout(() => c.abort(), 15000), antes = performance.now();
      let pausa = 0;
      try {
        const r = await fetch(`/api/lockes/${id}/pantalla/${usuario}?tras=${v.n}`, { headers: cabeceras(), cache: "no-store", redirect: "error", signal: c.signal });
        if (r.status === 200) {
          const d = await r.arrayBuffer(), x = new DataView(d), foto = await createImageBitmap(new Blob([d.slice(5)], { type: "image/jpeg" }));
          if (v.fin) return foto.close();
          v.foto?.close(); v.foto = foto; pintar(v);
          v.n = x.getUint32(0); dice(x.getUint8(4) ? "En pausa." : "");
          if (!grande && abiertas.size > 1) pausa = RITMO * abiertas.size - (performance.now() - antes);
        } else if (r.status === 204) dice("Esperando imagen…");
        else {
          const e = (await r.json().catch(() => null))?.error;
          if (!v.fin) dice(r.status === 404 ? `${nombre} no está jugando ahora. Si vuelve, seguirá aquí.` : typeof e === "string" ? e : "No se puede ver ahora.");
          if (r.status === 401) return;
          pausa = 4000;
        }
      } catch { if (!v.fin) dice("Se ha cortado la imagen. Vuelvo a intentarlo…"); pausa = 2000; }
      finally { clearTimeout(tope); }
      if (pausa > 0) await espera(pausa);
    }
  }
  return { nodo, abrir, cerrar, viendo: usuario => abiertas.has(usuario), lleno: () => abiertas.size >= MAXIMO };
}

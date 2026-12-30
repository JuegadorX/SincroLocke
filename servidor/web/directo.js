// Ver en directo la pantalla de alguien que juega desde el navegador. Pide las imágenes de una en una: si la conexión va justa hay menos, pero sin retraso acumulado.
const espera = ms => new Promise(si => setTimeout(si, ms));

export function visor(h, { id, cabeceras }) {
  const lienzo = h("canvas", { width: 256, height: 384 }), pinta = lienzo.getContext("2d", { alpha: false });
  const titulo = h("h2"), estado = h("p.suave", { role: "status" });
  const nodo = h("section.panel.directo", { hidden: true }, h("div.fila.entre", {}, titulo, h("button", { onclick: () => cerrar() }, "Cerrar")), lienzo, estado);
  let turno = 0, corte = null;
  function cerrar() { turno++; corte?.abort(); nodo.hidden = true; }
  const dice = t => { if (estado.textContent !== t) estado.textContent = t; };

  async function abrir({ id: usuario, nombre }) {
    cerrar();
    const mio = turno;
    let n = 0;
    titulo.textContent = `${nombre} en directo`; lienzo.setAttribute("aria-label", `Pantalla de ${nombre}`);
    pinta.fillRect(0, 0, 256, 384); dice("Conectando…");
    nodo.hidden = false; nodo.scrollIntoView({ block: "start", behavior: "smooth" });
    while (mio === turno) {
      if (document.hidden) { await espera(500); continue; }
      const c = corte = new AbortController(), tope = setTimeout(() => c.abort(), 15000);
      let pausa = 0;
      try {
        const r = await fetch(`/api/lockes/${id}/pantalla/${usuario}?tras=${n}`, { headers: cabeceras(), cache: "no-store", redirect: "error", signal: c.signal });
        if (r.status === 200) {
          const d = await r.arrayBuffer(), v = new DataView(d), foto = await createImageBitmap(new Blob([d.slice(5)], { type: "image/jpeg" }));
          if (mio !== turno) return;
          pinta.drawImage(foto, 0, 0, 256, 384); foto.close();
          n = v.getUint32(0); dice(v.getUint8(4) ? "En pausa." : "");
        } else if (r.status === 204) dice("Esperando imagen…");
        else {
          const e = (await r.json().catch(() => null))?.error;
          if (mio === turno) dice(r.status === 404 ? `${nombre} no está jugando ahora desde el navegador. Si vuelve, seguirá aquí.` : typeof e === "string" ? e : "No se puede ver ahora.");
          if (r.status === 401) return;
          pausa = 4000;
        }
      } catch { if (mio === turno) dice("Se ha cortado la imagen. Vuelvo a intentarlo…"); pausa = 2000; }
      finally { clearTimeout(tope); }
      if (pausa) await espera(pausa);
    }
  }
  return { nodo, abrir, cerrar };
}

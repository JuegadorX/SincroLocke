// La pestaña de torneos: organizar uno, el cuadro y los resultados. Quién pasa lo decide el servidor cuando los dos jugadores dicen lo mismo.
const RONDAS = ["Final", "Semifinales", "Cuartos", "Octavos"];
// La pestaña se vuelve a pintar con cada novedad: esto es para que no se mueva lo que estabas mirando
const abiertos = new Map(), lados = new Map();
const trofeo = h => h("img.trofeo", { src: "/trofeo.svg", alt: "", width: 24, height: 24 });

/** Los torneos que ha ganado alguien, para su tarjeta. */
export function trofeos(h, torneos, u, fecha) {
  const l = torneos.filter(t => t.ganador === u);
  return l.length > 0 && h("span.trofeos", { role: "img", "aria-label": l.length === 1 ? "Ha ganado 1 torneo" : `Ha ganado ${l.length} torneos`, title: `Ganó el torneo del ${l.map(t => fecha(t.momento)).join(" y el del ")}` }, trofeo(h), l.length > 1 && `×${l.length}`);
}

/** Mis combates en marcha en los que aún tengo que decir algo. */
export const pendientes = d => d.torneos.filter(t => t.estado === "abierto").flatMap(t => t.combates).filter(c => c.a && c.b && !c.ganador && [c.a, c.b].includes(d.yo) && (!(c.a === d.yo ? c.dice_a : c.dice_b) || (c.dice_a && c.dice_b))).length;

/** `P`: { h, api, id, admin, ficha, chapa, color, fecha, showdown(jugador, equipo), refrescar } */
export function pestanaTorneos(P, datos) {
  const { h, admin, ficha } = P, abierto = datos.torneos.find(t => t.estado === "abierto"), acabados = datos.torneos.filter(t => t.estado === "acabado");
  const err = h("p.error", { role: "alert" });
  const manda = async (t, d) => { await P.api(`/lockes/${P.id}/torneo${t ? "/" + t.id : ""}`, d); await P.refrescar(); };
  const boton = (texto, clase, f) => h("button" + clase, { onclick: async ev => { const b = ev.currentTarget; b.disabled = true; err.textContent = ""; try { await f(); } catch (e) { err.textContent = e.message; b.disabled = false; } } }, texto);

  function organizar() {
    const pueden = datos.jugadores.filter(j => j.sot !== null), fuera = datos.jugadores.filter(j => j.sot === null), fallo = h("p.error", { role: "alert" }), resumen = h("p.suave", { role: "status" });
    const cajas = pueden.map(j => h("input", { type: "checkbox", checked: true, value: j.id, onchange: () => cuenta() })), crear = h("button.principal", { type: "submit" }, "Hacer el cuadro");
    const cuenta = () => {
      const van = pueden.filter((_, i) => cajas[i].checked), n = van.length; let total = 1; while (total < n) total *= 2;
      const directos = van.slice(0, total - n).map(j => j.nombre);
      crear.disabled = n < 2;
      resumen.textContent = n < 2 ? "Hacen falta al menos dos jugadores." : `${n} jugadores. ` + (directos.length ? `${directos.length === 1 ? "Pasa" : "Pasan"} directo a la segunda ronda: ${directos.join(", ")}.` : "Nadie pasa directo.");
    };
    cuenta();
    ficha.replaceChildren(h("form.ficha", { onsubmit: async ev => {
      ev.preventDefault(); crear.disabled = true; fallo.textContent = "";
      try { await manda(null, { jugadores: cajas.filter(c => c.checked).map(c => +c.value) }); ficha.close(); } catch (e) { fallo.textContent = e.message; crear.disabled = false; }
    } }, h("h2", {}, "Organizar un torneo de Showdown"),
      h("p", {}, "Se emparejan por SOT: el primero contra el último, el segundo contra el penúltimo… Cada uno juega con el equipo que tiene ahora mismo, y ese no cambia durante el torneo."),
      h("div.miembros", {}, pueden.map((j, i) => h("label.casilla", {}, cajas[i], h("span", {}, j.nombre, " ", h("small.num", {}, `SOT ${j.sot}`))))),
      fuera.length > 0 && h("p.suave", {}, `Sin equipo ahora mismo: ${fuera.map(j => j.nombre).join(", ")}.`), resumen, fallo,
      h("div.fila", {}, crear, h("button", { type: "button", onclick: () => ficha.close() }, "Cancelar"))));
    ficha.showModal();
  }

  function decidir(t, c) {
    const fallo = h("p.error", { role: "alert" }), de = u => t.jugadores.find(j => j.id === u);
    ficha.replaceChildren(h("div.ficha", {}, h("h2", {}, "¿Quién ganó?"), h("p", {}, "Úsalo si no se ponen de acuerdo o alguien no contesta. En el cuadro se verá que lo has decidido tú, y no se puede cambiar."),
      h("div.fila", {}, [c.a, c.b].map(u => h("button", { onclick: async ev => { ev.currentTarget.disabled = true; try { await manda(t, { ronda: c.ronda, hueco: c.hueco, ganador: u, decidir: true }); ficha.close(); } catch (e) { fallo.textContent = e.message; } } }, `Ganó ${de(u).nombre}`))),
      fallo, h("button", { onclick: () => ficha.close() }, "Cancelar")));
    ficha.showModal();
  }

  /** Lo que tiene que hacer quien está mirando: su combate de ahora. */
  function turno(t) {
    const yo = t.jugadores.find(j => j.id === datos.yo), c = t.combates.find(x => !x.ganador && [x.a, x.b].includes(datos.yo));
    if (!yo) return null;
    if (!c) return h("p.panel", {}, "Has quedado fuera del torneo. Abajo puedes ver cómo sigue.");
    const otro = t.jugadores.find(j => j.id === (c.a === datos.yo ? c.b : c.a)), [mio, suyo] = c.a === datos.yo ? [c.dice_a, c.dice_b] : [c.dice_b, c.dice_a];
    const equipo = h("button", { onclick: () => P.showdown(yo, yo.equipo) }, "Mi equipo para Showdown");
    if (!otro) return h("section.panel.tuyo", {}, h("h2", {}, "Esperas rival"), h("p", {}, "Sale del combate que falta en el cuadro."), h("div.fila", {}, equipo));
    const di = u => boton(u === datos.yo ? "He ganado" : `Ha ganado ${otro.nombre}`, mio === u ? ".elegido" : "", () => manda(t, { ronda: c.ronda, hueco: c.hueco, ganador: u }));
    const gano = u => u === datos.yo ? "has ganado tú" : `ha ganado ${otro.nombre}`;
    return h("section.panel.tuyo", {}, h("h2", {}, "Te toca contra ", P.chapa(otro.id, otro.nombre)),
      h("p", {}, "Jugad el combate en Showdown con los equipos del torneo. Al acabar, cada uno dice aquí quién ha ganado."), h("div.fila", {}, equipo, h("button", { onclick: () => P.showdown(otro, otro.equipo) }, `Ver el de ${otro.nombre}`)),
      h("div.fila", {}, h("b", {}, "Resultado:"), di(datos.yo), di(otro.id)),
      mio && suyo ? h("p.error", {}, `No coincidís: tú dices que ${gano(mio)} y ${otro.nombre} dice lo contrario. Quien se haya equivocado, que lo cambie. Si no, decide el administrador.`)
        : mio ? h("p.suave", {}, `Has dicho que ${gano(mio)}. Falta que lo confirme ${otro.nombre}.`) : suyo ? h("p.aviso", {}, `${otro.nombre} dice que la victoria es ${suyo === datos.yo ? "tuya" : "suya"}. ¿Es así?`) : null);
  }

  function cuadro(t) {
    const de = u => t.jugadores.find(j => j.id === u), rondas = Math.max(...t.combates.map(c => c.ronda));
    const lado = (c, u) => {
      const j = de(u);
      return h("div.lado-c" + (j ? P.color(u) : "") + (c.ganador && u ? c.ganador === u ? ".gana" : ".pierde" : ""), {}, h("small.num", {}, j ? j.puesto : ""),
        h("b", { title: j?.nombre || "" }, j ? j.nombre : c.ronda === 1 ? "Pasa directo" : "Por decidir"), j && h("span.num.suave", {}, j.sot), c.ganador === u && u && c.b && h("span.visto", { role: "img", "aria-label": "Gana" }, "✓"));
    };
    const dicho = c => c.decidido ? "Lo decidió el administrador" : c.a && c.b && !c.ganador ? c.dice_a && c.dice_b ? "No coinciden" : c.dice_a || c.dice_b ? `Falta que lo confirme ${de(c.dice_a ? c.b : c.a).nombre}` : "Por jugar" : "";
    const nodo = h("div.cuadro", { role: "group", "aria-label": "Cuadro del torneo", tabIndex: 0, onscroll: () => nodo.isConnected && lados.set(t.id, nodo.scrollLeft) }, Array.from({ length: rondas }, (_, i) => h("section.ronda", {}, h("h3", {}, RONDAS[rondas - i - 1] || `Ronda ${i + 1}`),
      h("div.combates", {}, t.combates.filter(c => c.ronda === i + 1).map(c => h("div.cruce" + (c.a && c.b && !c.ganador ? ".vivo" : "") + (!c.b && c.ganador ? ".directo-c" : ""), {}, lado(c, c.a), lado(c, c.b),
        dicho(c) && h("div.pie-c", {}, h("small", {}, dicho(c)), admin && c.a && c.b && !c.ganador && h("button.liso", { onclick: () => decidir(t, c) }, "Decidir"))))))));
    queueMicrotask(() => nodo.scrollLeft = lados.get(t.id) || 0);
    return nodo;
  }

  const campeon = t => h("div.fila", {}, trofeo(h), h("h2", {}, "Ganó ", P.chapa(t.ganador, t.jugadores.find(j => j.id === t.ganador).nombre)), h("small", {}, `${P.fecha(t.momento)}, ${t.jugadores.length} jugadores`));
  return h("div.caja", {}, h("p", {}, "Cada dos gimnasios paráis las partidas y jugáis un torneo en Showdown. El cuadro se hace por SOT, la fuerza de cada equipo, y quien gana lleva un trofeo en su tarjeta."),
    !abierto && (admin ? h("div.fila", {}, h("button.principal", { onclick: organizar }, "Organizar torneo Showdown")) : h("p.panel.vacia", {}, "No hay ningún torneo en marcha. Los organiza el administrador desde la web.")), err,
    abierto && [turno(abierto), cuadro(abierto), admin && h("div.fila", {}, boton("Cancelar el torneo", ".liso", async () => { if (confirm("¿Cancelar este torneo? Se pierden sus resultados.")) await manda(abierto, { cancelar: true }); }))],
    acabados.map((t, i) => h("details.panel", { open: abiertos.get(t.id) ?? (!abierto && !i), ontoggle: ev => ev.target.isConnected && abiertos.set(t.id, ev.target.open) }, h("summary", {}, campeon(t)), cuadro(t))));
}

// La pestaña de torneos: la inscripción, el cuadro y los resultados. Quién pasa lo decide el servidor cuando los dos jugadores dicen lo mismo.
const RONDAS = ["Final", "Semifinales", "Cuartos", "Octavos"];
// La pestaña se vuelve a pintar con cada novedad: esto es para que no se mueva lo que estabas mirando
const abiertos = new Map(), lados = new Map();
const unos = (n, que) => `${n} ${que}${n === 1 ? "" : "s"}`;
const trofeo = h => h("img.trofeo", { src: "/trofeo.svg", alt: "", width: 24, height: 24 });

/** Los torneos que ha ganado alguien, para su tarjeta. */
export function trofeos(h, torneos, u, fecha) {
  const l = torneos.filter(t => t.ganador === u);
  return l.length > 0 && h("span.trofeos", { role: "img", "aria-label": l.length === 1 ? "Ha ganado 1 torneo" : `Ha ganado ${l.length} torneos`, title: `Ganó el torneo del ${l.map(t => fecha(t.momento)).join(" y el del ")}` }, trofeo(h), l.length > 1 && `×${l.length}`);
}

/** Si puedo apuntarme y no lo he hecho, y mis combates en marcha en los que aún tengo que decir algo. */
export const pendientes = d => d.torneos.filter(t => t.inscripcion && !t.jugadores.some(j => j.id === d.yo) && d.jugadores.some(j => j.id === d.yo && j.sot !== null)).length + d.torneos.filter(t => t.estado === "abierto").flatMap(t => t.combates).filter(c => c.a && c.b && !c.ganador && [c.a, c.b].includes(d.yo) && (!(c.a === d.yo ? c.dice_a : c.dice_b) || (c.dice_a && c.dice_b))).length;

/** Los equipos guardados del torneo en marcha: [{ id, nombre, equipo }]. Durante la inscripción el servidor solo da el propio. */
export const guardados = d => (d.torneos.find(t => t.estado === "abierto")?.jugadores || []).filter(j => j.equipo?.length);
/** Contra quién me toca en el torneo en marcha, si ya se sabe y no se ha decidido. */
export function rival(d) {
  const c = d.torneos.find(t => t.estado === "abierto")?.combates.find(c => c.a && c.b && !c.ganador && [c.a, c.b].includes(d.yo));
  return c ? guardados(d).find(j => j.id === (c.a === d.yo ? c.b : c.a)) : undefined;
}

/** `P`: { h, api, id, admin, ficha, chapa, color, fecha, limite, sprite, nombre, showdown(jugador, equipo), refrescar } */
export function pestanaTorneos(P, datos) {
  const { h, admin, ficha } = P, abierto = datos.torneos.find(t => t.estado === "abierto"), acabados = datos.torneos.filter(t => t.estado === "acabado");
  const err = h("p.error", { role: "alert" });
  const manda = async (t, d) => { await P.api(`/lockes/${P.id}/torneo${t ? "/" + t.id : ""}`, d); await P.refrescar(); };
  const boton = (texto, clase, f) => h("button" + clase, { onclick: async ev => { const b = ev.currentTarget; b.disabled = true; err.textContent = ""; try { await f(); } catch (e) { err.textContent = e.message; b.disabled = false; } } }, texto);

  /** Abre la inscripción, o cambia la fecha límite de la que hay (`t`). */
  function fecha(t) {
    const local = d => new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16), manana = new Date();
    manana.setDate(manana.getDate() + 1); manana.setHours(20, 0, 0, 0);
    const fallo = h("p.error", { role: "alert" }), listo = h("button.principal", { type: "submit" }, t ? "Cambiar la fecha" : "Abrir la inscripción");
    const limite = h("input", { type: "datetime-local", required: true, min: local(new Date()), value: local(t ? new Date(t.cierra * 1000) : manana) });
    ficha.replaceChildren(h("form.ficha", { onsubmit: async ev => {
      ev.preventDefault(); listo.disabled = true; fallo.textContent = "";
      try { await manda(t, { cierra: Math.floor(new Date(limite.value).getTime() / 1000) }); ficha.close(); } catch (e) { fallo.textContent = e.message; listo.disabled = false; }
    } }, h("h2", {}, t ? "Cambiar la fecha límite" : "Organizar un torneo de Showdown"),
      !t && h("p", {}, "Hasta la fecha límite, cada uno se apunta con el equipo que lleve en ese momento. Queda guardado y puede seguir con su partida. Al cerrarse, el cuadro se hace solo."),
      h("label", {}, "Fecha y hora límite", limite, h("small", {}, "En la hora de tu dispositivo. Cada uno la verá en la suya.")), fallo,
      h("div.fila", {}, listo, h("button", { type: "button", onclick: () => ficha.close() }, "Cancelar"))));
    ficha.showModal();
  }

  const falta = s => s < 60 ? "menos de un minuto" : s < 3600 ? unos(Math.floor(s / 60), "minuto") : s < 86400 ? unos(Math.floor(s / 3600), "hora") : unos(Math.floor(s / 86400), "día") + (s % 86400 >= 3600 ? ` y ${unos(Math.floor(s % 86400 / 3600), "hora")}` : "");
  const fila = equipo => h("div.van", {}, equipo.map(m => h("span.va", {}, P.sprite(m.especie, false, m.shiny), h("b", {}, P.nombre(m)), h("small.num", {}, `Nv. ${m.nivel}`))));

  function inscripcion(t) {
    const yo = datos.jugadores.find(j => j.id === datos.yo), mio = t.jugadores.find(j => j.id === datos.yo), sin = datos.jugadores.filter(j => !t.jugadores.some(x => x.id === j.id)), quedan = t.cierra - Date.now() / 1000;
    const vivos = yo?.estado ? yo.estado.equipo.filter(m => yo.fuerza.some(x => x.uid === m.uid)) : [];
    const chapas = l => h("div.chapas", {}, l.map(j => P.chapa(j.id, j.nombre)));
    return [h("section.panel.tuyo", {}, h("h2", {}, mio ? "Estás apuntado al torneo" : "Inscripción abierta"),
      h("p", {}, "Hasta el ", h("b", {}, P.limite(t.cierra)), quedan > 0 ? `. Queda${/^(1 \w+$|menos)/.test(falta(quedan)) ? "" : "n"} ${falta(quedan)}.` : ". Haciendo el cuadro…"),
      mio ? [h("p", {}, "Jugarás con este equipo, tal como está guardado. Sigue con tu partida sin miedo: lo que suba, cambie o muera desde ahora no cuenta."), fila(mio.equipo),
          h("div.fila", {}, h("button", { onclick: () => P.showdown(mio, mio.equipo) }, "Mi equipo para Showdown"),
            boton("Cambiarlo por el de ahora", "", async () => { if (confirm("Se guardará el equipo que llevas ahora mismo en lugar del que tenías. ¿Seguro?")) await manda(t, { apuntarse: true }); }),
            boton("Borrarme", ".liso", async () => { if (confirm("¿Borrarte del torneo?")) await manda(t, { apuntarse: false }); }))]
        : !yo ? h("p.suave", {}, "No juegas en este locke.")
        : vivos.length ? [h("p", {}, "Te apuntas con el equipo que llevas ahora. Se guarda tal cual, con sus niveles y ataques, y puedes seguir jugando: en el torneo se usa ese."), fila(vivos), h("div.fila", {}, boton("Apuntarme con este equipo", ".principal", () => manda(t, { apuntarse: true })))]
        : h("p.aviso", {}, "Para apuntarte necesitas algún Pokémon vivo en el equipo.")),
      h("section.panel", {}, h("h2", {}, t.jugadores.length === 1 ? "1 apuntado" : `${t.jugadores.length} apuntados`), t.jugadores.length > 0 && chapas(t.jugadores),
        sin.length > 0 && [h("p.suave", {}, "Faltan:"), chapas(sin)], h("p.suave", {}, "Los equipos de los demás no se ven aquí hasta que se cierre la inscripción.")),
      admin && h("div.fila", {}, h("button", { disabled: t.jugadores.length < 2, title: t.jugadores.length < 2 ? "Hacen falta al menos dos apuntados" : "", onclick: async ev => {
        const b = ev.currentTarget; if (!confirm("¿Cerrar ya la inscripción y hacer el cuadro? Nadie más podrá apuntarse ni cambiar su equipo.")) return;
        b.disabled = true; err.textContent = ""; try { await manda(t, { cerrar: true }); } catch (e) { err.textContent = e.message; b.disabled = false; }
      } }, "Cerrar ya y hacer el cuadro"), h("button", { onclick: () => fecha(t) }, "Cambiar la fecha límite"))];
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
  return h("div.caja", {}, h("p", {}, "Cada dos gimnasios paráis las partidas y jugáis un torneo en Showdown. Cada uno se apunta con su equipo antes de la fecha límite, el cuadro se hace por SOT, la fuerza de cada equipo, y quien gana lleva un trofeo en su tarjeta."),
    !abierto && (admin ? h("div.fila", {}, h("button.principal", { onclick: () => fecha() }, "Organizar torneo Showdown")) : h("p.panel.vacia", {}, "No hay ningún torneo en marcha. Los organiza el administrador desde la web.")), err,
    abierto && [abierto.inscripcion ? inscripcion(abierto) : [turno(abierto), cuadro(abierto)], admin && h("div.fila", {}, boton("Cancelar el torneo", ".liso", async () => { if (confirm(abierto.inscripcion ? "¿Cancelar este torneo? Se borran los equipos apuntados." : "¿Cancelar este torneo? Se pierden sus resultados.")) await manda(abierto, { cancelar: true }); }))],
    acabados.map((t, i) => h("details.panel", { open: abiertos.get(t.id) ?? (!abierto && !i), ontoggle: ev => ev.target.isConnected && abiertos.set(t.id, ev.target.open) }, h("summary", {}, campeon(t)), cuadro(t))));
}

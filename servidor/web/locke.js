// La vista de un locke: jugadores, rutas, niveles, cementerio, cajas, historial y chat. La usan la web (app.js) y la app para jugar (jugar/app.js).
// Todo el texto que viene de fuera se pinta con nodos de texto, nunca como HTML.
import { visor } from "./directo.js";

export function h(tipo, props, ...hijos) {
  const [t, ...cl] = tipo.split("."), e = document.createElement(t);
  if (cl.length) e.className = cl.join(" ");
  for (const [k, v] of Object.entries(props || {}))
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k in e) e[k] = v; else e.setAttribute(k, v);
  e.append(...hijos.flat(9).filter(x => x !== null && x !== undefined && x !== false));
  return e;
}

/** `api(ruta, datos)`: habla con el servidor. `admin`: enseña lo que solo puede hacer el administrador. `botones()`: lo que va junto al título. `cada`: ms entre repasos. `cabeceras()`: las de la sesión, si no va por cookie. `alLeer(id)`: hasta qué mensaje del chat se ha visto. */
export function vistaLocke({ id, api, T, admin = false, botones, cada = 30000, cabeceras = () => ({}), alLeer = () => {} }) {
let pestana = "rutas", cajasDe = null, datos = null;
const ficha = h("dialog", { onclick: e => { if (e.target === ficha) ficha.close(); } });
const especie = n => T.especies[n] || "¿?";
const lugar = n => T.lugares[n] || (n >= 2000 ? "Intercambio o regalo" : "Lugar desconocido");
const sprite = (n, muerto, shiny) => h("img.sprite" + (muerto ? ".muerto" : ""), {
  src: `https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/${shiny ? "shiny/" : ""}${n}.png`, alt: "", loading: "lazy", width: 64, height: 64 });
const cuando = t => new Date(t * 1000).toLocaleString("es-ES", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const reloj = s => `${Math.floor(s / 3600)} h ${String(Math.floor(s / 60) % 60).padStart(2, "0")} min`;
const bits = n => { let c = 0; for (; n; n &= n - 1) c++; return c; };

// --- equipo para Showdown ---
let S = null;
async function verShowdown(j) {
  const { exportar } = await import("/showdown.js");
  S ??= await (await fetch("/showdown.json")).json();
  const muertos = new Set(datos.muertes.filter(m => m.usuario === j.id).map(m => m.uid));
  const { texto, avisos } = exportar(j.estado.equipo, muertos, T, S, j.gen);
  const formato = g => g === 9 ? [h("b", {}, "Custom Game"), " (el de S/V Singles)"] : h("b", {}, `[Gen ${g}] Custom Game`);
  const copiar = h("button.principal", { onclick: async () => {
    try { await navigator.clipboard.writeText(area.value); copiar.textContent = "Copiado"; } catch { area.select(); }
  } }, "Copiar");
  const area = h("textarea", { readOnly: true, rows: 12, value: texto, "aria-label": "Equipo para Showdown", spellcheck: false });
  ficha.replaceChildren(h("div.ficha", {}, h("h2", {}, `Equipo de ${j.nombre} para Showdown`),
    texto ? [area, copiar, h("ol.pasos", {},
      h("li", {}, "En ", h("a", { href: "https://play.pokemonshowdown.com/teambuilder", rel: "noopener", target: "_blank" }, "Showdown"), ", abre Teambuilder, crea un equipo, pulsa Import/Export y pega el texto."),
      h("li", {}, "Poneos los dos un nombre en «Choose name». Uno pulsa «Find a user», escribe el nombre del otro y pulsa «Challenge»."),
      h("li", {}, "En «Format», busca «custom game». Solo aparece al retar a alguien: en la portada y en el Teambuilder no está."),
      j.gen ? h("li", {}, "Elige ", formato(j.gen), ". Es el que usa las mismas estadísticas y movimientos que vuestra ROM.")
        : j.gen === 0 ? h("li.error", {}, "Vuestra ROM tiene las estadísticas base aleatorias y Showdown no puede copiarlas. Lo demás sí es exacto. Elige ", formato(9), ".")
        : h("li", {}, "Si al randomizar actualizasteis estadísticas y movimientos, elige ", formato(9), ". Si no, ", formato(4), "."))]
      : h("p", {}, "Ahora mismo no tiene ningún Pokémon vivo en el equipo."),
    avisos.length > 0 && h("ul.pasos", {}, avisos.map(x => h("li.suave", {}, x))),
    h("button", { onclick: () => ficha.close() }, "Cerrar")));
  ficha.showModal();
  area.setSelectionRange(0, 0); area.scrollTop = 0;
}

// --- un locke ---
const muerto = (u, uid) => datos.muertes.find(m => m.usuario === u && m.uid === uid);

function tarjetaMon(u, m) {
  const f = muerto(u, m.uid), v = m.ps_max ? m.ps / m.ps_max : null;
  const barra = v !== null && !f && h("span.vida" + (v <= .2 ? ".poca" : v <= .5 ? ".media" : ""), {}, h("i", {}));
  if (barra) barra.firstChild.style.width = v * 100 + "%";
  return h("button.mon" + (f ? ".muerto" : ""), { onclick: () => verFicha(u, m), title: m.huevo ? "Huevo" : especie(m.especie) },
    m.huevo ? h("span.sprite", {}, "Huevo") : sprite(m.especie, false, m.shiny),
    h("span.nombre", {}, m.huevo ? "Huevo" : m.mote || especie(m.especie)), h("span.suave.num", {}, f ? "Muerto" : `Nv. ${m.nivel}`), barra);
}

function verFicha(u, m) {
  const f = muerto(u, m.uid), d = (t, x) => [h("dt", {}, t), h("dd", {}, x)];
  const est = ["PS", "Ataque", "Defensa", "Velocidad", "At. Esp.", "Def. Esp."];
  ficha.replaceChildren(h("div.ficha", {},
    h("div.fila", {}, sprite(m.especie, !!f, m.shiny), h("div", {}, h("h2", {}, m.mote || especie(m.especie)),
      h("p.suave", {}, `${especie(m.especie)}, nivel ${m.nivel}${["♂", "♀", ""][m.genero] ? " " + ["♂", "♀"][m.genero] : ""}${m.shiny ? ", variocolor" : ""}`),
      f && h("p.error", {}, `Murió en ${lugar(f.lugar)}`))),
    h("dl", {}, m.ps_max !== undefined && d("PS", `${m.ps} de ${m.ps_max}`), d("Naturaleza", T.naturalezas[m.naturaleza]), d("Habilidad", T.habilidades[m.habilidad] || "—"),
      d("Objeto", m.objeto ? T.objetos[m.objeto] || "—" : "Ninguno"), d("Movimientos", m.movs.map(x => T.movimientos[x] || "—").join(", ") || "—"),
      d("Conseguido en", `${lugar(m.lugar)}${m.nivel_captura ? `, a nivel ${m.nivel_captura}` : ""}`)),
    h("div.tabla", {}, h("table.num", {}, h("thead", {}, h("tr", {}, h("th", {}), est.map(x => h("th", {}, x)))),
      h("tbody", {}, [["IV", m.ivs], ["EV", m.evs]].map(([n, v]) => h("tr", {}, h("th", {}, n), v.map(x => h("td", {}, x))))))),
    h("button", { onclick: () => ficha.close() }, "Cerrar")));
  ficha.showModal();
}

function anular(tipo, id) {
  return admin && h("button.liso", { title: "Anular", onclick: async () => {
    const motivo = prompt("Motivo para anularlo. Quedará escrito en el historial:");
    if (motivo) try { await api(`/lockes/${datos.locke.id}/anular`, { tipo, id, motivo }); refrescar(); } catch (e) { alert(e.message); }
  } }, "Anular");
}

function tarjetaJugador(j) {
  const e = j.estado, avisos = datos.historial.filter(x => x.usuario === j.id && esAviso(x)).length;
  const n = datos.muertes.filter(x => x.usuario === j.id).length;
  return h("section.panel.jugador", {},
    h("div.fila.entre", {}, h("h2", {}, h("span.punto" + (j.conectado ? ".si" : ""), { title: j.conectado ? "Jugando ahora" : "Desconectado" }), j.nombre),
      avisos > 0 && h("button.avisos", { onclick: () => { pestana = "historial"; pintarLocke(); } }, avisos === 1 ? "1 aviso" : `${avisos} avisos`)),
    e ? h("p.suave.num", {}, [j.conectado ? (e.en_combate ? "Combatiendo en " : "En ") + lugar(T.mapas[e.mapa]) : "Visto el " + cuando(j.visto),
      reloj(e.tiempo), bits(e.medallas) === 1 ? "1 medalla" : `${bits(e.medallas)} medallas`, n === 1 ? "1 muerte" : `${n} muertes`].join(" · ")) : h("p.suave", {}, "Aún no ha empezado"),
    e && topeDe(e),
    h("div.equipo", {}, [...Array(6)].map((_, i) => e?.equipo[i] ? tarjetaMon(j.id, e.equipo[i]) : h("div.mon.vacio", {}))),
    h("button" + (j.en_directo ? ".principal" : ""), { disabled: !j.en_directo, onclick: () => directo.abrir(j) }, "Ver en directo"),
    j.conectado && !j.en_directo && h("small", {}, "Solo se puede ver a quien juega desde el navegador o el móvil."),
    !j.rom && datos.locke.roms > 0 && h("p.aviso", {}, "Todavía no tiene ROM asignada"),
    h("div.fila.botones", {}, h("button", { onclick: () => { pestana = "cajas"; cajasDe = j.id; pintarLocke(); } }, "Ver cajas"),
      e?.equipo.length > 0 && h("button", { onclick: () => verShowdown(j).catch(x => alert(x.message)) }, "Exportar a Showdown")));
}

// --- niveles máximos ---
const porNivel = l => l.sort((a, b) => T.topes[a].nivel - T.topes[b].nivel), serie = (a, b) => Array.from({ length: b - a }, (_, i) => a + i);
const JOHTO = porNivel(serie(0, 8)), LIGA = 16, KANTO = porNivel(serie(8, 16)), ROJO = 17;
/** Por dónde va: la medalla más fácil que le falta. La Liga no da medalla, así que se queda ahí hasta la primera de Kanto. */
const siguiente = m => JOHTO.find(i => !(m >> i & 1)) ?? (m >> 8 ? KANTO.find(i => !(m >> i & 1)) ?? ROJO : LIGA);
function topeDe(e) {
  const t = T.topes[siguiente(e.medallas)], pasados = e.equipo.filter(m => !m.huevo && m.nivel > t.nivel);
  return h("p.tope", {}, "Nivel máximo ahora: ", h("b", {}, t.nivel), h("span.suave", {}, ` (${t.lider})`),
    pasados.length > 0 && h("span.aviso", {}, ` Se pasa: ${pasados.map(m => `${m.mote || especie(m.especie)}, nivel ${m.nivel}`).join("; ")}`));
}
function niveles() {
  const van = i => datos.jugadores.filter(j => j.estado && siguiente(j.estado.medallas) === i).map(j => j.nombre).join(", ");
  const fila = i => { const t = T.topes[i], v = van(i); return h("tr" + (v && ".ahora"), {}, h("th", { scope: "row" }, t.lider, v && h("small", {}, `Van por aquí: ${v}`)), h("td.num", {}, h("b", {}, t.nivel)), h("td", {}, t.medalla || "Ninguna"), h("td", {}, t.sitio)); };
  return h("div.caja", {}, h("p", {}, h("b", {}, "No puedes pasarte del nivel máximo de cada gimnasio. "), "Cuenta el equipo que llevas al empezar el combate contra el líder: subir de nivel durante esa pelea vale."),
    h("div.tabla", {}, h("table", {}, h("thead", {}, h("tr", {}, ["Contra", "Nivel máximo", "Medalla", "Dónde"].map(x => h("th", {}, x)))), h("tbody", {}, [...JOHTO, LIGA, ...KANTO, ROJO].map(fila)))),
    h("p.suave", {}, "Se comprueba solo al ganar cada medalla y, si alguien se pasó, sale un aviso. La Liga y Rojo no dan medalla, así que ahí no se comprueba. A Aníbal, Fredo y Yasmina, y a los de Kanto, puedes ir en otro orden: cuenta el nivel de cada uno."));
}

// --- intercambios ---
const quien = id_ => datos.jugadores.find(j => j.id === id_)?.nombre || "Alguien", unMon = m => `${m.mote && m.mote.toLowerCase() !== especie(m.especie).toLowerCase() ? `${m.mote} (${especie(m.especie)})` : especie(m.especie)}, nivel ${m.nivel}`;
const faltan = new Map();                             // lo último que ha dicho el servidor de cada intercambio
async function trata(x, que) {
  try { const r = await api(`/lockes/${id}/intercambio/${x.id}`, { que }); faltan.set(x.id, r.faltan); } catch (e) { faltan.set(x.id, [e.message]); }
  await refrescarYa();
}
const refrescarYa = () => cargar().catch(() => {});
function intercambios() {
  const mio = datos.jugadores.some(j => j.id === datos.yo), l = datos.intercambios;
  const lado = (u, m) => h("div.lado", {}, h("small", {}, `${quien(u)} da`), sprite(m.especie, false, m.shiny), h("b", {}, unMon(m)));
  const carta = x => {
    const soy = [x.de, x.a].includes(datos.yo), otro = quien(x.de === datos.yo ? x.a : x.de), f = faltan.get(x.id) || [];
    const b = (t, que, p) => h("button" + (p ? ".principal" : ""), { onclick: ev => { ev.target.disabled = true; trata(x, que); } }, t);
    return h("section.panel.trato", {}, h("div.trueque", {}, lado(x.de, x.doy), h("span", { "aria-hidden": "true" }, "⇄"), lado(x.a, x.pido)),
      x.estado === "hecho" ? h("p.suave", {}, `Hecho el ${cuando(x.momento)}.`) : x.estado === "propuesto" ? h("p", {}, soy && x.de === datos.yo ? `Esperando a que ${otro} conteste.` : `Propuesta de ${quien(x.de)}.`)
        : h("p", {}, "Aceptado. Los dos tenéis que dejar el Pokémon en el PC, guardar desde el menú del juego y salir. Después, uno pulsa «Hacer el cambio»."),
      f.length > 0 && h("ul.faltan", { role: "status" }, f.map(t => h("li", {}, t))),
      soy && x.estado !== "hecho" && h("div.fila", {}, x.estado === "propuesto" && x.a === datos.yo && b("Aceptar", "aceptar", true), x.estado === "aceptado" && datos.locke.intercambios && b("Hacer el cambio", "cambiar", true),
        b(x.estado === "propuesto" && x.a === datos.yo ? "Rechazar" : "Cancelar", "cancelar")));
  };
  return h("div.caja", {}, !datos.locke.intercambios ? h("p.panel.vacia", {}, "En este locke no se permiten intercambios." + (admin ? " Puedes activarlos en «Añadir jugadores»." : " Los activa el administrador.")) :
    h("div.caja", {}, h("p", {}, "Cambia un Pokémon con otro jugador, uses lo que uses para jugar. Los dos llegan con su nivel, sus ataques, sus IV y su objeto, y no evolucionan por el cambio. Como en cualquier intercambio, ganan más experiencia y pueden no obedecerte si tienen demasiado nivel para tus medallas."),
      mio && datos.jugadores.length > 1 && h("div.fila", {}, h("button.principal", { onclick: () => proponer().catch(e => alert(e.message)) }, "Proponer un intercambio"))),
    l.length > 0 && l.map(carta), datos.locke.intercambios && !l.length && h("p.panel.vacia", {}, "Todavía no hay ningún intercambio."));
}
async function proponer() {
  const otros = datos.jugadores.filter(j => j.id !== datos.yo && j.estado), err = h("p.error", { role: "alert" });
  if (!otros.length || !datos.jugadores.find(j => j.id === datos.yo)?.estado) throw Error("Los dos tenéis que haber empezado a jugar.");
  const opciones = async u => {
    const j = datos.jugadores.find(x => x.id === u), c = await api(`/lockes/${id}/cajas/${u}`), vale = m => !m.huevo && !muerto(u, m.uid);
    const grupo = (t, l) => l.length > 0 && h("optgroup", { label: t }, l.map(m => h("option", { value: m.uid }, unMon(m))));
    return [h("option", { value: "" }, "Elige un Pokémon"), ...[grupo("En el PC", c.flatMap(x => x.mons).filter(vale)), grupo("En el equipo", j.estado.equipo.filter(vale))].filter(Boolean)];
  };
  const doy = h("select", { required: true }, await opciones(datos.yo)), pido = h("select", { required: true });
  const con = h("select", { onchange: () => pon() }, otros.map(j => h("option", { value: j.id }, j.nombre)));
  const pon = async () => { const u = +con.value; pido.disabled = true; try { const o = await opciones(u); if (u === +con.value) { pido.replaceChildren(...o); pido.disabled = false; } } catch (e) { err.textContent = e.message; } };
  await pon();
  ficha.replaceChildren(h("form.ficha", { onsubmit: async ev => {
    ev.preventDefault(); err.textContent = "";
    const b = ev.target.querySelector("[type=submit]"); b.disabled = true;
    try { await api(`/lockes/${id}/intercambio`, { con: +con.value, doy: doy.value, pido: pido.value }); ficha.close(); await refrescarYa(); } catch (e) { err.textContent = e.message; b.disabled = false; }
  } }, h("h2", {}, "Proponer un intercambio"), h("label", {}, "Yo doy", doy), h("label", {}, "A", con), h("label", {}, "Y me da", pido),
    err, h("div.fila", {}, h("button.principal", { type: "submit" }, "Proponer"), h("button", { type: "button", onclick: () => ficha.close() }, "Cancelar"))));
  if (!ficha.open) ficha.showModal();
}

function rutas() {
  const orden = [...new Set(datos.encuentros.map(e => e.lugar))].sort((a, b) => lugar(a).localeCompare(lugar(b), "es", { numeric: true }));
  if (!orden.length) return h("p.panel.vacia", {}, "Aquí saldrá el primer Pokémon de cada ruta en cuanto alguien se cruce con uno.");
  return h("div.caja", {}, h("div.tabla", {}, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Ruta"), datos.jugadores.map(j => h("th", {}, j.nombre)))),
    h("tbody", {}, orden.map(l => h("tr", {}, h("th", { scope: "row" }, lugar(l)), datos.jugadores.map(j => {
      const e = datos.encuentros.find(x => x.lugar === l && x.usuario === j.id);
      if (!e) return h("td", {}, h("span.suave", {}, "Sin encuentro"));
      const f = muerto(j.id, e.uid), [cl, t] = f ? ["caido", "Muerto"] : e.capturado ? ["vivo", "Capturado"] : ["", e.repetido ? "Repetido, puede pasar" : "No capturado"];
      const s = datos.saltados.filter(x => x.lugar === l && x.usuario === j.id).map(x => especie(x.especie));
      return h("td", {}, h("div.enc" + (e.capturado ? "" : ".huido"), {}, sprite(e.especie, !!f, e.shiny),
        h("span", {}, h("b", {}, especie(e.especie)), h("small" + (cl && "." + cl), {}, `Nv. ${e.nivel} · ${t}`), s.length > 0 && h("small", {}, `Saltó a ${s.join(" y a ")}, repetido`)), anular("encuentro", e.id)));
    })))))), h("p.suave", {}, "Cuenta el primero de cada ruta. Si ya tenías uno de su línea evolutiva, puedes pasar y cuenta el siguiente."));
}

const cajasVistas = new Map();
const cementerio = () => datos.muertes.length ? h("div.tumbas", {}, [...datos.muertes].reverse().map(m => h("div.tumba", {}, sprite(m.especie, true),
  h("b", {}, m.mote || especie(m.especie)), h("span", {}, `${especie(m.especie)}, nivel ${m.nivel}`), h("span.suave", {}, `De ${datos.jugadores.find(j => j.id === m.usuario)?.nombre}`),
  h("span.suave", {}, lugar(m.lugar)), m.rival && h("span.suave", {}, `Contra ${especie(m.rival)}`), h("span.suave", {}, cuando(m.momento)), anular("muerte", m.id))))
  : h("p.panel.vacia", {}, "Nadie ha perdido un Pokémon todavía.");

function cajas() {
  if (!datos.jugadores.length) return h("p.panel.vacia", {}, "Todavía no hay jugadores.");
  const j = datos.jugadores.find(x => x.id === cajasDe) || datos.jugadores[0], clave = `${datos.locke.id}/${j.id}`, hueco = h("div.caja", {}, h("p.suave", {}, "Cargando…"));
  const poner = c => {
    const llenas = c.filter(x => x.mons.length);
    hueco.replaceChildren(...(llenas.length ? llenas.map(x => h("section.caja", {}, h("h2", {}, x.nombre), h("div.rejilla", {}, x.mons.map(m => tarjetaMon(j.id, m)))))
      : [h("p.panel.vacia", {}, `${j.nombre} no tiene nada en las cajas.`)]));
  };
  if (cajasVistas.has(clave)) poner(cajasVistas.get(clave));       // lo último conocido, sin parpadeo
  api(`/lockes/${datos.locke.id}/cajas/${j.id}`).then(c => { cajasVistas.set(clave, c); poner(c); }).catch(e => hueco.replaceChildren(h("p.error", {}, e.message)));
  return h("div.caja", {}, h("div.fila", {}, datos.jugadores.map(x => h("button" + (x === j ? ".principal" : ""), { onclick: () => { cajasDe = x.id; pintarLocke(); } }, x.nombre))), hueco);
}

const FRASE = {
  empieza: d => `empieza su partida como ${d.nombre}`,
  encuentro: d => `se encuentra con ${especie(d.especie)} de nivel ${d.nivel}${d.shiny ? " variocolor" : ""} en ${lugar(d.lugar)}${d.tenia ? `. Está repetido (ya tenía a ${especie(d.tenia)}), así que puede pasar al siguiente` : ""}`,
  repetido: d => `se ha saltado a ${especie(d.especie)} en ${lugar(d.lugar)} porque ya tenía a ${especie(d.tenia)}` + (d.cual ? ` y ha capturado al siguiente, ${especie(d.cual)}. Es válido: lo confirma ${d.por}` : ". Cuenta el siguiente"),
  captura: d => `captura a ${especie(d.especie)} en ${lugar(d.lugar)}`,
  muerte: d => `pierde a ${d.mote || especie(d.especie)} (${especie(d.especie)}, nivel ${d.nivel}) en ${lugar(d.lugar)}${d.rival ? ` contra ${especie(d.rival)}` : ""}`,
  reinicio: d => `ha reiniciado el juego y ha perdido ${d.de - d.a} segundos`,
  anulado: d => `tenía anotad${d.que === "muerte" ? "a una muerte" : "o un encuentro"} (${especie(d.especie)}, ${lugar(d.lugar)}) que ${d.por} ha anulado: ${d.motivo}`,
  revisado: d => `tenía un aviso que ${d.por} ha dado por revisado: ${d.motivo}`,
  aviso_atras: d => `ha vuelto atrás en el tiempo: de ${reloj(d.de)} a ${reloj(d.a)}. Ha cargado un estado o una partida anterior`,
  aviso_hueco: d => `ha jugado ${Math.round((d.a - d.de) / 60)} min sin el lanzador abierto`,
  aviso_otra_partida: d => `ha cambiado a otra partida distinta (${d.nombre})`,
  aviso_muerto_usado: d => `ha sacado a combatir a ${d.mote || especie(d.especie)}, que estaba muerto`,
  aviso_captura_extra: d => `ha capturado en ${lugar(d.lugar)} un Pokémon que no era el primero`,
  medalla: d => `gana la Medalla ${T.topes[d.medalla].medalla} contra ${T.topes[d.medalla].lider}. ` + (d.maximo === null ? "No se ha podido comprobar el nivel de su equipo: necesita el lanzador nuevo o jugó por fuera"
    : d.maximo > d.tope ? `Entró con uno de nivel ${d.maximo} y el máximo era ${d.tope}` : `Entró con el equipo a nivel ${d.maximo} como mucho, dentro del máximo (${d.tope})`),
  aviso_nivel: d => `se ha pasado del nivel máximo de ${T.topes[d.medalla].lider} (${d.tope}). Antes del combate llevaba a ${d.mons.map(m => `${m.mote || especie(m.especie)} a nivel ${m.nivel}`).join(", ")}`,
  intercambio: d => `y ${quien(d.con)} han hecho un intercambio: da a ${unMon(d.da)} y recibe a ${unMon(d.recibe)}`,
  aviso_clon: d => `vuelve a tener a ${d.mote || especie(d.especie)}, que ya había cambiado con otro jugador. Ha seguido desde una partida de antes del intercambio`,
  aviso_trucos: () => "tiene activados los trucos de melonDS",
};
const aclarado = x => datos.historial.find(y => (y.tipo === "repetido" || y.tipo === "revisado") && y.datos.aviso === x.id);
const esAviso = x => x.tipo.startsWith("aviso_") && !aclarado(x);
const aclarar = x => admin && x.tipo === "aviso_captura_extra" && !aclarado(x) && h("button.liso", { onclick: async () => {
  if (!confirm("¿El primero de esa ruta era de una línea evolutiva que ya tenía? El servidor lo comprobará, y quedará escrito en el historial que lo confirmas tú.")) return;
  try { await api(`/lockes/${datos.locke.id}/repetido`, { aviso: x.id }); refrescar(); } catch (e) { alert(e.message); }
} }, "Era un repetido");
const revisar = x => admin && esAviso(x) && h("button.liso", { onclick: async () => {
  const motivo = prompt("¿Por qué lo das por revisado? Dejará de salir arriba, y el motivo quedará escrito en el historial:");
  if (motivo) try { await api(`/lockes/${datos.locke.id}/revisar`, { aviso: x.id, motivo }); refrescar(); } catch (e) { alert(e.message); }
} }, "Dar por revisado");
const historial = () => datos.historial.length ? h("div.panel", {}, h("ul.sucesos", {}, datos.historial.map(x => h("li", {}, h("small.num", {}, cuando(x.momento)),
  h("span" + (esAviso(x) ? ".aviso" : ""), {}, h("b", {}, datos.jugadores.find(j => j.id === x.usuario)?.nombre || "Alguien"), " ", (FRASE[x.tipo] || (() => x.tipo))(x.datos), x.tipo.startsWith("aviso_") && aclarado(x) && (aclarado(x).tipo === "revisado" ? " (revisado)" : " (aclarado: el primero era un repetido)"), " ", aclarar(x), " ", revisar(x))))))
  : h("p.panel.vacia", {}, "Aquí quedará escrito todo lo que pase.");

const PESTANAS = { rutas: ["Rutas", rutas], niveles: ["Niveles máximos", niveles], cementerio: ["Cementerio", cementerio], cajas: ["Cajas", cajas], intercambios: ["Intercambios", intercambios], historial: ["Historial", historial] };

// --- chat ---
const lista = h("ul.chat", { "aria-live": "polite", "aria-label": "Mensajes" }), errChat = h("p.error", { role: "alert" }), escribe = h("input", { maxLength: 400, placeholder: "Escribe un mensaje", "aria-label": "Mensaje", autocomplete: "off", enterKeyHint: "send" });
const manda = async d => { errChat.textContent = ""; try { await api(`/lockes/${id}/chat`, d); await cargar(); return true; } catch (e) { errChat.textContent = e.message; } };
const chat = h("section.panel", {}, h("h2", {}, "Chat"), lista, h("form.fila.escribir", { onsubmit: async ev => {
  ev.preventDefault();
  const t = escribe.value.trim(), b = ev.target.lastChild;
  if (!t || b.disabled) return;
  b.disabled = true;
  if (await manda({ texto: t })) { escribe.value = ""; lista.scrollTop = lista.scrollHeight; }
  b.disabled = false;
} }, escribe, h("button.principal", { type: "submit" }, "Enviar")), errChat);
let puestos = null;
function pintarChat() {
  const clave = datos.mensajes.map(m => m.id).join();
  alLeer(datos.mensajes.at(-1)?.id || 0);
  if (clave === puestos) return;                     // sin tocar nada si no hay novedades: no se pierde por dónde ibas leyendo
  const abajo = puestos === null || lista.scrollHeight - lista.scrollTop - lista.clientHeight < 40;
  puestos = clave;
  lista.replaceChildren(...(datos.mensajes.length ? datos.mensajes.map(m => h("li", {}, h("div", {}, h("b", {}, m.nombre), " ", h("small.num", {}, cuando(m.momento)),
    (admin || m.usuario === datos.yo) && h("button.liso", { "aria-label": `Borrar el mensaje de ${m.nombre}`, onclick: () => confirm("¿Borrar este mensaje?") && manda({ borrar: m.id }) }, "Borrar")), h("p", {}, m.texto)))
    : [h("li.suave", {}, "Aún no hay mensajes. Escribe el primero.")]));
  if (abajo) lista.scrollTop = lista.scrollHeight;
}

const porContestar = () => datos.intercambios.filter(x => x.a === datos.yo && x.estado === "propuesto").length;
function pintarLocke() {
  zona.replaceChildren(
    h("div.fila.entre", {}, h("h1", {}, datos.locke.nombre), botones && h("div.fila", {}, botones())),
    ...[!datos.locke.comun && !datos.locke.roms && h("p.panel.error", {}, "A este locke le falta la ROM. El administrador puede subirla desde la lista de lockes."),
    datos.jugadores.length ? h("div.jugadores", {}, datos.jugadores.map(tarjetaJugador)) : h("p.panel.vacia", {}, "Este locke todavía no tiene jugadores.")].filter(Boolean),
    h("div.pestanas", { role: "tablist" }, Object.entries(PESTANAS).filter(([k]) => k !== "intercambios" || datos.locke.intercambios || datos.intercambios.length || admin).map(([k, [t]]) => h("button", { role: "tab", "aria-selected": String(k === pestana), onclick: () => { pestana = k; pintarLocke(); } }, t, k === "intercambios" && porContestar() > 0 && h("span.cuenta", { "aria-label": `${porContestar()} por contestar` }, porContestar())))),
    PESTANAS[pestana][1]());
  chat.hidden = false;
  pintarChat();
}

const zona = h("div.locke"), directo = visor(h, { id, cabeceras }), nodo = h("div.locke", {}, zona, directo.nodo, chat, ficha);
chat.hidden = true;
let espera = null, pedido = false, cerrada = false;
async function cargar() { const d = await api("/lockes/" + id); if (!cerrada) { datos = d; pintarLocke(); } }
async function refrescar() {
  if (cerrada) return;
  if (espera) { pedido = true; return; }
  espera = setTimeout(() => { espera = null; if (pedido) { pedido = false; refrescar(); } }, 1500);
  try { await cargar(); } catch { /* ya se volverá a pedir */ }
}
const reloj_ = setInterval(() => datos && !document.hidden && refrescar(), cada);
return { nodo, ficha, cargar, refrescar, datos: () => datos, cerrar() { cerrada = true; directo.cerrar(); clearInterval(reloj_); ficha.close(); } };
}

// La vista de un locke: jugadores, rutas, niveles, cementerio, cajas, historial y chat. La usan la web (app.js) y la app para jugar (jugar/app.js).
// Todo el texto que viene de fuera se pinta con nodos de texto, nunca como HTML.
import { esPara, sugerencias, trozos } from "/menciones.js";
import { TIPOS, tiposDe } from "./calcula.js";
import { barra } from "./barra.js";
import { calculadora } from "./calculadora.js";
import { columnas, elegirColumnas, leerColumnas } from "./columnas.js";
import { visor } from "./directo.js";
import { pendientes, pestanaTorneos, trofeos } from "./torneo.js";

export function h(tipo, props, ...hijos) {
  const [t, ...cl] = tipo.split("."), e = document.createElement(t);
  if (cl.length) e.className = cl.join(" ");
  for (const [k, v] of Object.entries(props || {}))
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k in e) e[k] = v; else e.setAttribute(k, v);
  e.append(...hijos.flat(9).filter(x => x !== null && x !== undefined && x !== false));
  return e;
}

export const sprite = (n, muerto, shiny) => h("img.sprite" + (muerto ? ".muerto" : ""), {
  src: `https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/versions/generation-iv/heartgold-soulsilver/${shiny ? "shiny/" : ""}${n}.png`, alt: "", loading: "lazy", width: 80, height: 80 });      // los del propio juego

/** `api(ruta, datos)`: habla con el servidor. `admin`: enseña lo que solo puede hacer el administrador. `botones(datos)`: lo que va junto al título. `volver()`: el enlace de salida, encima. `cada`: ms entre repasos. `cabeceras()`: las de la sesión, si no va por cookie. `alLeer(id)`: hasta qué mensaje del chat se ha visto. */
export function vistaLocke({ id, api, T, admin = false, botones, volver, cada = 30000, cabeceras = () => ({}), alLeer = () => {} }) {
let pestana = "rutas", cajasDe = null, datos = null;
const ficha = h("dialog", { onclick: e => { if (e.target === ficha) ficha.close(); } });
const especie = n => T.especies[n] || "¿?";
const lugar = n => T.lugares[n] || (n >= 2000 ? "Intercambio o regalo" : "Lugar desconocido");
const cuando = t => new Date(t * 1000).toLocaleString("es-ES", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const soloDia = t => new Date(t * 1000).toLocaleDateString("es-ES", { day: "numeric", month: "long" });
const limite = t => new Date(t * 1000).toLocaleString("es-ES", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
const reloj = s => `${Math.floor(s / 3600)} h ${String(Math.floor(s / 60) % 60).padStart(2, "0")} min`;
const bits = n => { let c = 0; for (; n; n &= n - 1) c++; return c; };

// --- equipo para Showdown ---
let S = null;
/** `equipo`: el que quedó guardado al apuntarse a un torneo, si no es el de ahora. */
async function verShowdown(j, equipo) {
  const { exportar } = await import("/showdown.js");
  S ??= await (await fetch("/showdown.json")).json();
  const muertos = new Set(equipo ? [] : datos.muertes.filter(m => m.usuario === j.id).map(m => m.uid));
  const { texto, avisos } = exportar(equipo || j.estado.equipo, muertos, T, S, j.gen);
  const formato = g => g === 9 ? [h("b", {}, "Custom Game"), " (el de S/V Singles)"] : h("b", {}, `[Gen ${g}] Custom Game`);
  const copiar = h("button.principal", { onclick: async () => {
    try { await navigator.clipboard.writeText(area.value); copiar.textContent = "Copiado"; } catch { area.select(); }
  } }, "Copiar");
  const area = h("textarea", { readOnly: true, rows: 12, value: texto, "aria-label": "Equipo para Showdown", spellcheck: false });
  ficha.replaceChildren(h("div.ficha", {}, h("h2", {}, `Equipo de ${j.nombre} para Showdown`), equipo && h("p.suave", {}, "Es el guardado al apuntarse al torneo."),
    texto ? [area, copiar, h("ol.pasos", {},
      h("li", {}, "Abre ", h("a", { href: "https://play.pokemonshowdown.com/teambuilder", rel: "noopener", target: "_blank" }, "Showdown"), " y ponte nombre en «Choose name»."),
      h("li", {}, "En Teambuilder, crea un equipo, dale a importar, pega el texto tal cual y pulsa importar otra vez."),
      h("li", {}, "Sal de ahí. Da igual el formato que tenga el equipo y que «Validate» dé error."),
      h("li", {}, "En «Find a user», escribe el nombre del otro y pulsa «Challenge»."),
      h("li", {}, "En «Format», busca «custom game», que solo sale al retar."),
      j.gen ? h("li", {}, "Elige ", formato(j.gen), ". Es el que usa las mismas estadísticas y movimientos que vuestra ROM.")
        : j.gen === 0 ? h("li.error", {}, "Vuestra ROM tiene las estadísticas base aleatorias y Showdown no puede copiarlas. Lo demás sí es exacto. Elige ", formato(9), ".")
        : h("li", {}, "Si al randomizar actualizasteis estadísticas y movimientos, elige ", formato(9), ". Si no, ", formato(4), "."),
      h("li", {}, "Debajo, elige tu equipo y manda el reto."))]
      : h("p", {}, "Ahora mismo no tiene ningún Pokémon vivo en el equipo."),
    avisos.length > 0 && h("ul.pasos", {}, avisos.map(x => h("li.suave", {}, x))),
    h("button", { onclick: () => ficha.close() }, "Cerrar")));
  ficha.showModal();
  area.setSelectionRange(0, 0); area.scrollTop = 0;
}

// --- lo que aprende y cómo evoluciona ---
const voz = new Audio();
voz.volume = .35;
/** El grito que hace en el juego. Si el navegador no sabe leerlo o no hay red, no pasa nada. */
function grito(n) { voz.src = `https://raw.githubusercontent.com/PokeAPI/cries/main/cries/pokemon/legacy/${n}.ogg`; voz.play().catch(() => {}); }

const AMISTAD = "al subir de nivel con mucha amistad", conObjeto = o => T.objetos[o] || "un objeto";
const EVOLUCIONA = { 1: () => AMISTAD, 2: () => AMISTAD + ", de día", 3: () => AMISTAD + ", de noche", 4: n => `al nivel ${n}`, 5: () => "por intercambio", 6: o => `por intercambio, llevando ${conObjeto(o)}`, 7: o => `con ${conObjeto(o)}`,
  8: n => `al nivel ${n}, con más Ataque que Defensa`, 9: n => `al nivel ${n}, con el mismo Ataque que Defensa`, 10: n => `al nivel ${n}, con más Defensa que Ataque`, 11: n => `al nivel ${n}, si le toca al azar`, 12: n => `al nivel ${n}, si le toca al azar`,
  13: n => `al nivel ${n}`, 14: n => `al nivel ${n}, con un hueco en el equipo y una Poké Ball`, 15: () => "al subir de nivel con mucha belleza", 16: o => `con ${conObjeto(o)}, solo machos`, 17: o => `con ${conObjeto(o)}, solo hembras`,
  18: o => `al subir de nivel de día, llevando ${conObjeto(o)}`, 19: o => `al subir de nivel de noche, llevando ${conObjeto(o)}`, 20: x => `al subir de nivel sabiendo ${T.movimientos[x]}`, 21: x => `al subir de nivel con ${especie(x)} en el equipo`,
  22: n => `al nivel ${n}, solo machos`, 23: n => `al nivel ${n}, solo hembras`, 24: () => "en un sitio que no existe en este juego", 25: () => "en un sitio que no existe en este juego", 26: () => "en un sitio que no existe en este juego" };
const familias = new Map(), saberes = new Map();
const NATURALEZA = ["Ataque", "Defensa", "Velocidad", "At. Esp.", "Def. Esp."];
const queNaturaleza = n => n % 6 ? `+10 % ${NATURALEZA[n / 5 | 0]}, −10 % ${NATURALEZA[n % 5]}` : "No cambia ninguna estadística";
/** Qué hacen ataques y habilidades en la ROM de ese jugador. Se pide una vez por jugador. */
function saber(u) {
  const k = id + "/" + u;
  if (!saberes.has(k)) saberes.set(k, api(`/lockes/${id}/aprende/${u}`).then(s => { if (!s.ataques.length) saberes.delete(k); return s; }, () => { saberes.delete(k); return { ataques: [], habilidades: [] }; }));
  return saberes.get(k);
}
const chapaTipo = a => h("span.tipo.t" + a[0], {}, TIPOS[a[0]]);
/** Tipo, categoría, números y qué hace, con los datos de su ROM. */
const explica = ([, cat, pot, pre, pp, prob, texto]) => [h("p.datos", {}, [["Físico", "Especial", "De estado"][cat], cat < 2 && (pot > 1 ? `Potencia ${pot}` : "Potencia variable"), pre ? `Precisión ${pre}` : cat < 2 && "No falla", `${pp} PP`, prob > 0 && prob < 100 && `Efecto ${prob} %`].filter(Boolean).map(x => x.replaceAll(" ", "\u00a0")).join(" · ")), h("p", {}, texto)];
/** Lo que sabe el servidor de ese Pokémon: su familia y cuánto tiene en cada estadística. */
function pideMon(u, m) {
  const k = [id, u, m.uid, m.especie, m.forma, m.nivel, m.evs].join("/");
  if (!familias.has(k)) familias.set(k, api(`/lockes/${id}/aprende/${u}/${m.uid}`).then(r => { if (!r.familia.length) familias.delete(k); return r; }, e => { familias.delete(k); throw e; }));
  return familias.get(k);
}
/** Sus movimientos por nivel, en qué evoluciona y los movimientos de cada evolución, según la ROM de ese jugador. */
function aprende(u, m) {
  const hueco = h("section.aprende", {}, h("p.suave", {}, "Cargando movimientos y evoluciones…"));
  const pinta = (l, s) => {
    if (!l.length) return hueco.replaceChildren(h("p.suave", {}, "Todavía no se sabe qué aprende: faltan los movimientos de su ROM." + (admin ? " Se añaden con herramientas/aprende.mjs." : "")));
    const nombre = new Map(l.map(x => [x.especie, x])), como = x => l.flatMap(y => y.evos.filter(e => e[2] === x).map(e => (y.especie === m.especie ? "" : `Desde ${especie(y.especie)}, `) + (EVOLUCIONA[e[0]]?.(e[1]) || "de otra forma")));
    const frase = t => t[0].toUpperCase() + t.slice(1), lista = h("div", {});
    const ver = x => {
      for (const b of fila.children) b.setAttribute("aria-pressed", String(+b.value === x));
      const movs = nombre.get(x).movs, ya = movs.filter(([, mov]) => mov), luego = movs.filter(([, mov]) => !mov);
      const tabla = (t, y, cl) => y.length > 0 && [h("h4", {}, t), h("ul.niveles" + cl, {}, y.map(([n, mov]) => h("li", {}, !mov ? h("div.misterio", {}, h("b.num", {}, n), h("span", { title: "Lo sabrás cuando llegue a ese nivel" }, "???")) : h("details", {}, h("summary", {}, h("b.num", {}, n), h("span", {}, T.movimientos[mov] || "—", m.movs.includes(mov) && h("small", {}, " Lo sabe")), chapaTipo(s.ataques[mov])), explica(s.ataques[mov])))))];
      lista.replaceChildren(...[x !== m.especie && [...new Set(como(x))].map(t => h("p", {}, frase(t) + ".")), tabla(`Aprende desde el nivel ${m.nivel}`, luego, ""), !luego.length && h("p.suave", {}, "Ya no aprende más por nivel."), tabla("Hasta su nivel de ahora", ya, ".ya")].flat(3).filter(Boolean));
    };
    const fila = h("div.familia", { role: "group", "aria-label": "Él y sus evoluciones" }, l.map(x => h("button", { value: x.especie, onclick: () => { ver(x.especie); grito(x.especie); } }, sprite(x.especie, false, m.shiny), h("b", {}, especie(x.especie)), h("small", {}, x.especie === m.especie ? "Ahora" : corto(l, x.especie)))));
    hueco.replaceChildren(h("h3", {}, l.length > 1 ? "Movimientos y evoluciones" : "Movimientos por nivel"), h("p.suave", {}, "Pulsa un movimiento para ver qué hace. Los que le quedan por aprender son un misterio."), ...(l.length > 1 ? [fila] : []), lista, ...(l.length > 1 ? [] : [h("p.suave", {}, "No evoluciona.")]));
    ver(m.especie);
  };
  Promise.all([pideMon(u, m), saber(u)]).then(([r, s]) => pinta(s.ataques.length ? r.familia : [], s)).catch(e => hueco.replaceChildren(h("p.error", {}, e.message)));
  return hueco;
}
const corto = (l, x) => { const [e, d] = l.flatMap(y => y.evos).find(y => y[2] === x); return [4, 8, 9, 10, 11, 12, 13, 14, 22, 23].includes(e) ? `Nivel ${d}` : [7, 16, 17].includes(e) ? conObjeto(d) : e < 4 ? "Amistad" : e < 7 ? "Intercambio" : e > 23 ? "No se puede" : "Especial"; };

// --- un locke ---
const muerto = (u, uid) => datos.muertes.find(m => m.usuario === u && m.uid === uid);

function tarjetaMon(u, m) {
  const f = muerto(u, m.uid), v = m.ps_max ? m.ps / m.ps_max : null;
  const barra = v !== null && !f && h("span.vida" + (v <= .2 ? ".poca" : v <= .5 ? ".media" : ""), {}, h("i", {}));
  if (barra) barra.firstChild.style.width = v * 100 + "%";
  return h("button.mon" + (f ? ".muerto" : ""), { onclick: () => { if (!m.huevo) grito(m.especie); verFicha(u, m); }, title: m.huevo ? "Huevo" : especie(m.especie) },
    m.huevo ? h("span.sprite", {}, "Huevo") : sprite(m.especie, false, m.shiny),
    h("span.nombre", {}, m.huevo ? "Huevo" : m.mote || especie(m.especie)), h("span.suave.num", {}, f ? "Muerto" : `Nv. ${m.nivel}`), barra);
}

// --- amistad y belleza ---
const AMIGOS = 220, SESION = 32;                       // con cuánta amistad se evoluciona, y la belleza que da cada corte de pelo o masaje
/** Una barra de 0 a 255, con la marca de lo que hace falta para evolucionar. */
function lazo(nombre, x, hace, como, ayuda) {
  const relleno = h("i", {}), marca = hace && h("span.marca", {}), listo = hace && x >= hace;
  relleno.style.width = x / 2.55 + "%";
  if (marca) marca.style.left = hace / 2.55 + "%";
  return h("div.lazo" + (listo ? ".listo" : ""), {}, h("b", {}, nombre), h("span.num", {}, listo ? x : `${x} de ${hace || 255}`), h("span.vida", { "aria-hidden": "true" }, relleno, marca),
    hace && h("small", {}, listo ? `Ya puede evolucionar: ${como}.` : `Le faltan ${hace - x} para evolucionar ${como}.${ayuda ? " " + ayuda(hace - x) : ""}`));
}
function lazos(m, evos) {
  const como = l => l.map(e => ({ 2: "de día", 3: "de noche" })[e[0]]).filter(Boolean).join(" o "), amigo = evos.filter(e => e[0] <= 3), guapo = evos.find(e => e[0] === 15);
  const viejo = t => h("p.suave", {}, `Evoluciona con ${t}. Se verá en cuanto vuelva a jugar.`);
  return [m.amistad !== undefined ? lazo("Amistad", m.amistad, amigo.length > 0 && AMIGOS, ["al subir de nivel", como(amigo)].filter(Boolean).join(", ")) : amigo.length > 0 && viejo("amistad"),
    guapo && (m.belleza === undefined ? viejo("belleza") : lazo("Belleza", m.belleza, guapo[1], "al subir de nivel", n => `Sube ${SESION} con cada corte de pelo en el subterráneo de Ciudad Trigal o masaje de la hermana de Azul en Pueblo Paleta (de 15:00 a 16:00): ${n > SESION ? `le quedan ${Math.ceil(n / SESION)}` : "le queda uno"}.`))].filter(Boolean);
}

let enFicha = null;                                    // el Pokémon que se está mirando: { u, uid, fijo, nodo, pon }
const fijoDe = (u, m) => JSON.stringify([m.especie, m.forma, m.nivel, m.mote, m.movs, m.objeto, m.habilidad, m.huevo, !!muerto(u, m.uid)]);
/** Con cada novedad, la ficha abierta se pone al día. Si solo cambian los números no se rehace: no se pierde por dónde se iba. */
function repasarFicha() {
  if (!ficha.open || !enFicha?.nodo.isConnected) return;
  const { u, uid, fijo, pon } = enFicha, m = datos.jugadores.find(j => j.id === u)?.estado?.equipo.find(x => x.uid === uid);
  if (!m) return;
  if (fijoDe(u, m) === fijo) return pon(m);
  const y = ficha.scrollTop, alto = ficha.firstChild.offsetHeight + "px";
  verFicha(u, m);
  const nueva = ficha.firstChild.style;                 // nace más corta: guarda el alto hasta que llegan los textos
  nueva.minHeight = alto; ficha.scrollTop = y;
  Promise.allSettled([saber(u), pideMon(u, m)]).then(() => setTimeout(() => nueva.minHeight = ""));
}

function verFicha(u, m) {
  const f = muerto(u, m.uid), d = (t, x) => [h("dt", {}, t), h("dd", {}, x)];
  const est = ["PS", "Ataque", "Defensa", "Velocidad", "At. Esp.", "Def. Esp."];
  const barra = x => { const i = h("i", {}); i.style.width = x / 31 * 100 + "%"; return h("span.vida" + (x < 11 ? ".poca" : x < 21 ? ".media" : ""), { "aria-hidden": "true" }, i); };
  const tiene = est.map(() => h("td", {}, h("b", {}, "—"))), evs = est.map(() => h("td", {})), ps = h("dd", {}), unidos = h("div.lazos", {});
  let ahora = null;
  const pon = m => {
    ahora = m;
    ps.textContent = `${m.ps} de ${m.ps_max}`; m.evs.forEach((x, i) => evs[i].textContent = x);
    if (m.huevo) return;
    const enlaza = r => unidos.replaceChildren(...lazos(m, !f && r?.familia.find(x => x.especie === m.especie)?.evos || []));
    if (!unidos.firstChild) enlaza();
    pideMon(u, m).then(r => { if (ahora !== m) return; enlaza(r); r.estadisticas?.forEach((x, i) => tiene[i].replaceChildren(h("b", {}, x))); }, () => enlaza());
  };
  pon(m);
  const habil = h("small", {}), movs = h("ul.movs", { "aria-label": "Movimientos" }, m.movs.map(x => h("li", {}, h("b", {}, T.movimientos[x] || "—"))));
  saber(u).then(s => {
    habil.textContent = s.habilidades[m.habilidad] || "";
    if (s.ataques.length) movs.replaceChildren(...m.movs.map(x => h("li", {}, h("b", {}, T.movimientos[x] || "—", s.ataques[x] && chapaTipo(s.ataques[x])), s.ataques[x] && explica(s.ataques[x]))));
  });
  ficha.replaceChildren(h("div.ficha", {},
    h("div.retrato", {}, sprite(m.especie, !!f, m.shiny), h("div", {}, h("h2", {}, m.mote || especie(m.especie)),
      h("p.suave", {}, `${especie(m.especie)}, nivel ${m.nivel}${["♂", "♀", ""][m.genero] ? " " + ["♂", "♀"][m.genero] : ""}${m.shiny ? ", variocolor" : ""}`),
      !m.huevo && h("div.chapas", { "aria-label": "Tipos" }, [...new Set(tiposDe(T, m.especie, m.forma))].map(t => chapaTipo([t]))),
      f && h("p.error", {}, `Murió en ${lugar(f.lugar)}`))),
    h("dl", {}, m.ps_max !== undefined && [h("dt", {}, "PS"), ps], d("Naturaleza", [T.naturalezas[m.naturaleza], h("small", {}, queNaturaleza(m.naturaleza))]), d("Habilidad", [T.habilidades[m.habilidad] || "—", habil]),
      d("Objeto", m.objeto ? T.objetos[m.objeto] || "—" : "Ninguno"), d("Conseguido en", `${lugar(m.lugar)}${m.nivel_captura ? `, a nivel ${m.nivel_captura}` : ""}`)),
    unidos, movs,
    h("table.num.ivs", {}, h("thead", {}, h("tr", {}, h("th", {}), h("th", {}, "Tiene"), h("th", { colSpan: 2 }, "IV"), h("th", {}, "EV"))),
      h("tbody", {}, est.map((n, i) => h("tr", {}, h("th", { scope: "row" }, n), tiene[i], h("td", {}, m.ivs[i]), h("td", {}, barra(m.ivs[i])), evs[i])))),
    !m.huevo && aprende(u, m),
    h("button", { onclick: () => ficha.close() }, "Cerrar")));
  enFicha = { u, uid: m.uid, fijo: fijoDe(u, m), nodo: unidos, pon };
  if (!ficha.open) ficha.showModal();
  ficha.scrollTop = 0;
}

function anular(tipo, id) {
  return admin && h("button.liso.quitar", { title: "Anular", "aria-label": "Anular", onclick: async () => {
    const motivo = prompt("Motivo para anularlo. Quedará escrito en el historial:");
    if (motivo) try { await api(`/lockes/${datos.locke.id}/anular`, { tipo, id, motivo }); refrescar(); } catch (e) { alert(e.message); }
  } }, "✕");
}

/** Cada jugador, siempre con su color. */
const color = u => ".j" + (datos.jugadores.find(j => j.id === u)?.color ?? 0);
const chapa = j => h("span.chapa" + color(j.id), {}, j.nombre);
function medallas(e) {
  const n = bits(e.medallas), pinta = l => l.map(i => h("i" + (e.medallas >> i & 1 ? ".si" : ""), { title: `Medalla ${T.topes[i].medalla}` }));
  return h("div.medallas", { role: "img", "aria-label": n === 1 ? "1 medalla" : `${n} medallas` }, pinta(JOHTO), e.medallas >> 8 > 0 && pinta(KANTO));
}

/** Qué es el SOT y de dónde sale el de cada uno. */
function verSot(j) {
  const de = uid => j.estado.equipo.find(m => m.uid === uid), suma = j.fuerza.reduce((s, x) => s + x.total, 0), mayor = Math.max(...j.fuerza.map(x => x.total));
  const barra = x => { const i = h("i", {}); i.style.width = x / mayor * 100 + "%"; return h("span.vida", { "aria-hidden": "true" }, i); };
  ficha.replaceChildren(h("div.ficha", {}, h("h2", {}, `SOT de ${j.nombre}: ${j.sot}`),
    h("p", {}, "SOT es la fuerza del equipo (strength of team), en puntos como los del ELO. Solo cuenta las estadísticas de los vivos que lleva encima, con su nivel, IV, EV y naturaleza. Un equipo recién empezado ronda los 1000, y tener el doble de estadísticas que otro son unos 240 puntos más."),
    h("table.num.ivs", {}, h("tbody", {}, j.fuerza.map(x => h("tr", {}, h("th", { scope: "row" }, unMon(de(x.uid))), h("td", {}, x.total), h("td", {}, barra(x.total)))), h("tr", {}, h("th", { scope: "row" }, h("b", {}, "Total")), h("td", {}, h("b", {}, suma)), h("td", {})))),
    j.gen === 0 && h("p.suave", {}, "Es aproximado: su ROM tiene las estadísticas base aleatorias."),
    h("button", { onclick: () => ficha.close() }, "Cerrar")));
  ficha.showModal();
}

function tarjetaJugador(j) {
  // Siempre las mismas seis filas, también para quien no ha empezado: así quedan todas a la misma altura
  const e = j.estado || { medallas: 0, tiempo: 0, equipo: [] }, { nuevos, total } = j.avisos;
  const n = datos.muertes.filter(x => x.usuario === j.id).length;
  const equipo = e.equipo, cifra = (x, t) => h("span", {}, h("b.num", {}, x), " ", t);
  return h("section.panel.jugador" + color(j.id) + (j.conectado ? ".jugando-ya" : ""), {},
    h("div.fila.entre", {}, h("h2", {}, h("span.punto" + (j.conectado ? ".si" : ""), { title: j.conectado ? "Jugando ahora" : "Desconectado" }), h("span", { title: j.nombre }, j.nombre), trofeos(h, datos.torneos, j.id, soloDia)),
      j.sot !== null && h("button.sot", { title: "Fuerza del equipo", onclick: () => verSot(j) }, h("small", {}, "SOT"), " ", h("b.num", {}, j.sot))),
    h("div.fila.entre", {}, j.estado ? h("p.suave", {}, j.conectado ? (e.en_combate ? "Combatiendo en " : "En ") + lugar(T.mapas[e.mapa]) : "Visto el " + cuando(j.visto)) : h("p.suave", {}, "Aún no ha empezado"),
      nuevos > 0 && h("button.avisos", { title: "Avisos sin revisar", onclick: () => verAvisos(j) }, `${nuevos} sin revisar`)),
    h("div.fila.entre", {}, medallas(e), h("p.cifras.suave", {}, cifra(reloj(e.tiempo), ""), cifra(n, n === 1 ? "muerte" : "muertes"),
      h("button.historicos", { title: "Avisos que ha tenido en todo el locke, también los revisados", onclick: () => verAvisos(j) }, cifra(total, total === 1 ? "aviso" : "avisos")))),
    h("div", {}, topeDe(e), !j.rom && datos.locke.roms > 0 && h("p.aviso", {}, "Todavía no tiene ROM asignada")),
    h("div.equipo", {}, [...Array(6)].map((_, i) => equipo[i] ? tarjetaMon(j.id, equipo[i]) : h("div.mon.vacio", {}))),
    h("div.fila.botones", {}, directo.viendo(j.id) ? h("button.directo-ya", { onclick: () => directo.cerrar(j.id) }, "Dejar de ver")
      : h("button.directo-ya" + (j.en_directo ? ".principal" : ""), { disabled: !j.en_directo || directo.lleno(), title: directo.lleno() ? "Ya ves cuatro a la vez: cierra una" : "", onclick: () => directo.abrir(j) }, "Ver en directo"),
      h("button", { disabled: !j.estado, onclick: () => { pestana = "cajas"; cajasDe = j.id; pintarLocke(); pestanas.scrollIntoView({ block: "start", behavior: "smooth" }); } }, "Cajas"),
      h("button", { title: "Exportar a Showdown", disabled: !equipo.length, onclick: () => verShowdown(j).catch(x => alert(x.message)) }, "Showdown")));
}

// --- niveles máximos ---
const porNivel = l => l.sort((a, b) => T.topes[a].nivel - T.topes[b].nivel), serie = (a, b) => Array.from({ length: b - a }, (_, i) => a + i);
const JOHTO = porNivel(serie(0, 8)), LIGA = 16, KANTO = porNivel(serie(8, 16)), ROJO = 17;
/** Por dónde va: la medalla más fácil que le falta. La Liga no da medalla, así que se queda ahí hasta la primera de Kanto. */
const siguiente = m => JOHTO.find(i => !(m >> i & 1)) ?? (m >> 8 ? KANTO.find(i => !(m >> i & 1)) ?? ROJO : LIGA);
function topeDe(e) {
  const t = T.topes[siguiente(e.medallas)], pasados = e.equipo.filter(m => !m.huevo && m.nivel > t.nivel);
  return h("p.tope", {}, "Nivel máximo ", h("b.num", {}, t.nivel), h("span.suave", {}, ` hasta ${t.lider}`),
    pasados.length > 0 && h("span.aviso", {}, ` Se pasa: ${pasados.map(m => `${m.mote || especie(m.especie)}, nivel ${m.nivel}`).join("; ")}`));
}
function niveles() {
  const van = i => datos.jugadores.filter(j => j.estado && siguiente(j.estado.medallas) === i);
  const fila = i => { const t = T.topes[i], v = van(i); return h("tr" + (v.length ? ".ahora" : ""), {}, h("th", { scope: "row" }, t.lider, v.length > 0 && h("div.chapas", { title: "Van por aquí" }, v.map(chapa))), h("td.num", {}, h("b.nivel", {}, t.nivel)), h("td", {}, t.medalla || "Ninguna"), h("td", {}, t.sitio)); };
  const medio = ([quien, nivel, sitio]) => h("tr.medio", {}, h("th", { scope: "row" }, quien), h("td.num", {}, nivel), h("td", {}, "Orientativo"), h("td", {}, sitio));
  return h("div.caja", {}, h("p", {}, h("b", {}, "No puedes pasarte del nivel máximo de cada gimnasio. "), "Cuenta el equipo que llevas al empezar el combate contra el líder: subir de nivel durante esa pelea vale. En pequeño van los combates importantes de entre medias: su nivel es solo para que veas cómo vas, no te limita."),
    h("div.tabla", {}, h("table", {}, h("thead", {}, h("tr", {}, ["Contra", "Nivel máximo", "Medalla", "Dónde"].map(x => h("th", {}, x)))), h("tbody", {}, [...JOHTO, LIGA, ...KANTO, ROJO].flatMap(i => [...(T.intermedios[i] || []).map(medio), fila(i)])))),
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

/** Los repetidos que ha dejado pasar en una ruta, juntos por especie: en la tabla solo cabe cuántos. */
function verSaltos(j, l, s) {
  const veces = new Map(); for (const x of s) veces.set(x, (veces.get(x) || 0) + 1);
  ficha.replaceChildren(h("div.ficha", {}, h("h2", {}, `${j.nombre} en ${lugar(l)}`), h("p", {}, `Ha dejado pasar ${s.length} porque ya tenía alguno de su línea evolutiva. Es válido.`),
    h("div.van", {}, [...veces].sort((a, b) => b[1] - a[1]).map(([x, n]) => h("span.va", {}, sprite(x), h("b", { title: especie(x) }, especie(x)), h("small.num", {}, n === 1 ? "1 vez" : `${n} veces`)))),
    h("button", { onclick: () => ficha.close() }, "Cerrar")));
  ficha.showModal();
}
/** El administrador le devuelve a alguien el Pokémon de evento de la Ruta 36. */
const ARBOL = 184;
function devolverEvento() {
  const lista = h("div.caja"), err = h("p.error", { role: "alert" });
  const pinta = () => lista.replaceChildren(...datos.jugadores.filter(j => j.estado).map(j => {
    const pedido = datos.devolver.includes(j.id), ya = datos.eventos.some(e => e.usuario === j.id && e.lugar === ARBOL && e.capturado);
    return h("div.fila.devolver", {}, chapa(j), h("span.suave", {}, ya ? "Ya lo ha capturado" : pedido ? "Le llegará al andar" : ""), !ya && h("button.liso", { onclick: async ev => {
      err.textContent = ""; ev.target.disabled = true;
      try { await api(`/lockes/${id}/evento`, { usuario: j.id, dar: !pedido }); await refrescarYa(); } catch (e) { err.textContent = e.message; }
      pinta();
    } }, pedido ? "Cancelar" : "Devolver"));
  }));
  pinta();
  ficha.replaceChildren(h("div.ficha", {}, h("h2", {}, `Devolver el evento de la ${lugar(ARBOL)}`),
    h("p", {}, "Si lo derrotó o huyó, podrá volver a intentarlo. Le llega al dar unos pasos en el juego fuera de esa ruta, y queda escrito en el historial que se lo has devuelto tú."),
    lista, err, h("button", { onclick: () => ficha.close() }, "Cerrar")));
  ficha.showModal();
}
/** A quién se ve en Rutas y en qué orden. */
const pref = leerColumnas(id);
function verColumnas() {
  const { lista, fuera } = elegirColumnas({ h, id, chapa, pref, jugadores: () => datos.jugadores, alCambiar: () => pintarLocke() });
  ficha.replaceChildren(h("div.ficha", {}, h("h2", {}, "Columnas de Rutas"), h("p.suave", {}, "Marca a quién quieres ver y arrastra para ordenar. Solo cambia en este dispositivo."),
    lista, h("div.fila", {}, h("button.principal", { onclick: () => ficha.close() }, "Listo"), fuera)));
  ficha.showModal();
}
function rutas() {
  const { todos, vistos } = columnas(datos.jugadores, pref), deVistos = x => vistos.some(j => j.id === x.usuario), ocultos = todos.length - vistos.length;
  const orden = [...new Set([...datos.encuentros, ...datos.eventos].filter(deVistos).map(e => e.lugar))].sort((a, b) => lugar(a).localeCompare(lugar(b), "es", { numeric: true }));
  const nada = () => h("td", {}, h("span.nada", { "aria-label": "Sin encuentro" }, "—"));
  const evento = (l, j) => {
    const suyos = datos.eventos.filter(x => x.lugar === l && x.usuario === j.id), si = suyos.filter(x => x.capturado), ver = si.length ? si : suyos.slice(-1);
    return ver.length ? h("td", {}, ver.map(e => {
      const f = muerto(j.id, e.uid), [cl, t] = f ? ["caido", "Muerto"] : e.capturado ? ["vivo", "Capturado"] : ["", "No capturado"];
      return h("div.enc" + (e.capturado ? "" : ".huido"), {}, sprite(e.especie, !!f, e.shiny), h("span", {}, h("span", {}, h("b", {}, especie(e.especie)), h("small.num", {}, ` Nv. ${e.nivel}`)), h("small" + (cl && "." + cl), {}, t)));
    })) : nada();
  };
  const elegir = todos.length > 1 && h("div.fila", {}, h("button", { onclick: verColumnas }, "Ordenar y ocultar"), ocultos > 0 && h("span.suave", {}, ocultos === 1 ? "1 jugador oculto" : `${ocultos} jugadores ocultos`));
  if (!orden.length) return h("div.caja", {}, ocultos > 0 && elegir, h("p.panel.vacia", {}, "Aquí saldrá el primer Pokémon de cada ruta en cuanto alguien se cruce con uno."));
  return h("div.caja", {}, elegir, h("div.tabla", {}, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Ruta"), vistos.map(j => h("th", {}, chapa(j))))),
    h("tbody", {}, orden.flatMap(l => [datos.encuentros.some(e => e.lugar === l && deVistos(e)) && h("tr", {}, h("th", { scope: "row" }, lugar(l)), vistos.map(j => {
      const e = datos.encuentros.find(x => x.lugar === l && x.usuario === j.id);
      if (!e) return nada();
      const f = muerto(j.id, e.uid), [cl, t] = f ? ["caido", "Muerto"] : e.capturado ? ["vivo", "Capturado"] : ["", e.repetido ? "Repetido, puede pasar" : "No capturado"];
      const s = datos.saltados.filter(x => x.lugar === l && x.usuario === j.id).map(x => x.especie);
      return h("td", {}, h("div.enc" + (e.capturado ? "" : ".huido"), {}, sprite(e.especie, !!f, e.shiny),
        h("span", {}, h("span", {}, h("b", {}, especie(e.especie)), h("small.num", {}, ` Nv. ${e.nivel}`)), h("small" + (cl && "." + cl), {}, t), s.length > 0 && (s.length === 1 ? h("small", {}, `Saltó a ${especie(s[0])}, repetido`) : h("button.saltos", { title: "Ver cuáles", onclick: () => verSaltos(j, l, s) }, `Saltó ${s.length} repetidos`))), anular("encuentro", e.id)));
    })), datos.eventos.some(e => e.lugar === l && deVistos(e)) && h("tr", {}, h("th", { scope: "row" }, lugar(l), h("small.de-evento", {}, "Evento")), vistos.map(j => evento(l, j)))]).filter(Boolean)))),
    h("p.suave", {}, "Cuenta el primero de cada ruta. Si ya tenías uno de su línea evolutiva, puedes pasar y cuenta el siguiente. Los de evento, como los legendarios o el árbol de la Ruta 36, son legales y van aparte."),
    admin && h("div.fila", {}, h("button", { onclick: devolverEvento }, `Devolver el evento de la ${lugar(ARBOL)}`)));
}

/** Quién da cada huevo, con los números del juego, en el orden en que salen. */
const ORIGEN = new Map([[2013, "Sr. Pokémon"], [2014, "Primo"], [2000, "Guardería"]]);
function huevos() {
  if (!datos.huevos.length) return h("p.panel.vacia", {}, "Aquí saldrá lo que le toque a cada uno al abrir un huevo.");
  const de = x => ORIGEN.has(x.origen) ? x.origen : x.origen === null ? null : 0, filas = [...ORIGEN, [0, "Otros"], [null, "Por saber"]].filter(([o]) => datos.huevos.some(x => de(x) === o));
  return h("div.caja", {}, h("div.tabla", {}, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Huevo de"), datos.jugadores.map(j => h("th", {}, chapa(j))))),
    h("tbody", {}, filas.map(([o, t]) => h("tr", {}, h("th", { scope: "row" }, t), datos.jugadores.map(j => {
      const suyos = datos.huevos.filter(x => x.usuario === j.id && de(x) === o);
      return h("td", {}, suyos.length ? suyos.map(x => {
        const f = datos.muertes.some(m => m.uid === x.uid);           // puede haber muerto con otro, si lo intercambió
        return h("div.enc", {}, sprite(x.especie, f, x.shiny), h("span", {}, h("b", {}, especie(x.especie)), f ? h("small.caido", {}, "Muerto") : h("small", {}, lugar(x.lugar))));
      }) : h("span.nada", { "aria-label": "Ninguno" }, "—"));
    })))))), h("p.suave", {}, "Debajo de cada uno, dónde se abrió. Los huevos sin abrir no salen." + (filas.at(-1)[0] === null ? " De los que están «Por saber», se verá quién dio el huevo cuando su dueño vuelva a jugar." : "")));
}

const cajasVistas = new Map();
const tumba = m => h("div.tumba", {}, sprite(m.especie, true),
  h("b", {}, m.mote || especie(m.especie)), h("span", {}, `${especie(m.especie)}, nivel ${m.nivel}`),
  h("span.suave", {}, lugar(m.lugar)), m.rival && h("span.suave", {}, `Contra ${especie(m.rival)}`), h("span.suave", {}, cuando(m.momento)), anular("muerte", m.id));
/** Una parcela por jugador, en el mismo orden que las tarjetas. */
function cementerio() {
  const l = datos.jugadores.map(j => ({ j, suyas: datos.muertes.filter(m => m.usuario === j.id).reverse() })), vivos = l.filter(x => !x.suyas.length && x.j.estado);
  if (!datos.muertes.length) return h("p.panel.vacia", {}, "Nadie ha perdido un Pokémon todavía.");
  return h("div.caja", {}, l.filter(x => x.suyas.length).map(({ j, suyas }) => h("section.panel.parcela" + color(j.id), {}, h("h2", {}, j.nombre, h("small", {}, suyas.length === 1 ? "1 muerto" : `${suyas.length} muertos`)), h("div.tumbas", {}, suyas.map(tumba)))),
    vivos.length > 0 && h("p.panel.fila", {}, "Sin bajas por ahora: ", vivos.map(x => chapa(x.j))));
}

function cajas() {
  if (!datos.jugadores.length) return h("p.panel.vacia", {}, "Todavía no hay jugadores.");
  const j = datos.jugadores.find(x => x.id === cajasDe) || datos.jugadores.find(x => x.id === datos.yo && x.estado) || datos.jugadores.find(x => x.estado) || datos.jugadores[0], clave = `${datos.locke.id}/${j.id}`, hueco = h("div.caja", {}, h("p.suave", {}, "Cargando…"));
  const poner = c => {
    const llenas = c.filter(x => x.mons.length);
    hueco.replaceChildren(...(llenas.length ? llenas.map(x => h("section.pc", {}, h("h2", {}, x.nombre, h("small.num", {}, `${x.mons.length} de 30`)), h("div.rejilla", {}, x.mons.map(m => tarjetaMon(j.id, m)))))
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
  evento: d => `se encuentra con ${especie(d.especie)} de nivel ${d.nivel}${d.shiny ? " variocolor" : ""} en ${lugar(d.lugar)}. Es un Pokémon de evento: es legal y no cuenta como el de la ruta`,
  devuelto: d => d.estaba ? `aún tiene en su sitio el Pokémon de evento de ${lugar(d.lugar)}, así que no hacía falta que ${d.por} se lo devolviera` : `puede volver a intentar capturar el Pokémon de evento de ${lugar(d.lugar)}. Se lo devuelve ${d.por}`,
  captura: d => `captura a ${especie(d.especie)} en ${lugar(d.lugar)}${d.evento ? ". Es de evento, así que va aparte" : ""}`,
  huevo: d => `abre un huevo en ${lugar(d.lugar)} y sale ${especie(d.especie)}${d.shiny ? " variocolor" : ""}`,
  regalo: d => `recibe ${d.objeto === 50 ? `${d.cuantos} Carameloraros por sus medallas` : d.objeto === 216 ? "el Repartir Exp" : `la MT${String(d.objeto - 327).padStart(2, "0")} con Destello`}`,
  muerte: d => `pierde a ${d.mote || especie(d.especie)} (${especie(d.especie)}, nivel ${d.nivel}) en ${lugar(d.lugar)}${d.rival ? ` contra ${especie(d.rival)}` : ""}`,
  reinicio: d => `ha reiniciado el juego y ha perdido ${d.de - d.a} segundos`,
  anulado: d => `tenía anotad${d.que === "muerte" ? "a una muerte" : "o un encuentro"} (${especie(d.especie)}, ${lugar(d.lugar)}) que ${d.por} ha anulado: ${d.motivo}`,
  revisado: d => `tenía un aviso que ${d.por} ha dado por revisado: ${d.motivo}`,
  descartado: d => `tenía un aviso que era un error y no cuenta. Lo quita ${d.por}: ${d.motivo}`,
  aviso_atras: d => `ha vuelto atrás en el tiempo: de ${reloj(d.de)} a ${reloj(d.a)}. Ha cargado un estado o una partida anterior`,
  aviso_hueco: d => `ha jugado ${Math.round((d.a - d.de) / 60)} min por fuera de Sincrolocke`,
  aviso_otra_partida: d => `ha cambiado a otra partida distinta (${d.nombre})`,
  aviso_muerto_usado: d => `ha sacado a combatir a ${d.mote || especie(d.especie)}, que estaba muerto`,
  aviso_captura_extra: d => `ha capturado en ${lugar(d.lugar)} un Pokémon que no era el primero`,
  medalla: d => `gana la Medalla ${T.topes[d.medalla].medalla} contra ${T.topes[d.medalla].lider}. ` + (d.maximo === null ? "No se ha podido comprobar el nivel de su equipo: jugó por fuera"
    : d.maximo > d.tope ? `Entró con uno de nivel ${d.maximo} y el máximo era ${d.tope}` : `Entró con el equipo a nivel ${d.maximo} como mucho, dentro del máximo (${d.tope})`),
  aviso_nivel: d => `se ha pasado del nivel máximo de ${T.topes[d.medalla].lider} (${d.tope}). Antes del combate llevaba a ${d.mons.map(m => `${m.mote || especie(m.especie)} a nivel ${m.nivel}`).join(", ")}`,
  intercambio: d => `y ${quien(d.con)} han hecho un intercambio: da a ${unMon(d.da)} y recibe a ${unMon(d.recibe)}`,
  aviso_clon: d => `vuelve a tener a ${d.mote || especie(d.especie)}, que ya había cambiado con otro jugador. Ha seguido desde una partida de antes del intercambio`,
  torneo_abre: d => `abre la inscripción de un torneo de Showdown, hasta el ${limite(d.cierra)}`,
  torneo_plazo: d => `cambia la fecha límite del torneo de Showdown: el ${limite(d.cierra)}`,
  torneo_apunta: d => d.otra ? "cambia el equipo con el que va al torneo de Showdown" : `se apunta al torneo de Showdown con ${d.cuantos === 1 ? "1 Pokémon" : `${d.cuantos} Pokémon`}`,
  torneo_sale: () => "se borra del torneo de Showdown",
  torneo: d => `pone en marcha un torneo de Showdown con ${d.jugadores} jugadores`,
  torneo_gana: d => `gana el torneo de Showdown, con ${d.jugadores} jugadores. En la final vence a ${quien(d.contra)}`,
  torneo_cancelado: d => d.pocos ? "no puede hacer el torneo de Showdown: se ha acabado el plazo con menos de dos apuntados" : "cancela el torneo de Showdown que estaba en marcha",
  aviso_trucos: () => "tiene activados los trucos del emulador",
};
/** Lo último que dijo el administrador de un aviso: que está revisado, que era un repetido o que era un error. */
const aclarado = x => x.cierre !== undefined ? x.cierre : datos.historial.find(y => ["repetido", "revisado", "descartado"].includes(y.tipo) && y.datos.aviso === x.id);
const esAviso = x => x.tipo.startsWith("aviso_") && !aclarado(x);
const CIERRE = { revisado: "revisado", repetido: "aclarado: el primero era un repetido", descartado: "no cuenta: era un error" };
const aclarar = (x, tras = refrescar) => admin && x.tipo === "aviso_captura_extra" && !aclarado(x) && h("button.liso", { onclick: async () => {
  if (!confirm("¿El primero de esa ruta era de una línea evolutiva que ya tenía? El servidor lo comprobará, y quedará escrito en el historial que lo confirmas tú.")) return;
  try { await api(`/lockes/${datos.locke.id}/repetido`, { aviso: x.id }); tras(); } catch (e) { alert(e.message); }
} }, "Era un repetido");
const revisar = (x, tras = refrescar) => admin && esAviso(x) && h("button.liso", { onclick: async () => {
  const motivo = prompt("¿Por qué lo das por revisado? Dejará de salir en rojo, pero seguirá contando en sus avisos de siempre. El motivo quedará escrito en el historial:");
  if (motivo) try { await api(`/lockes/${datos.locke.id}/revisar`, { aviso: x.id, motivo }); tras(); } catch (e) { alert(e.message); }
} }, "Dar por revisado");
const descartar = (x, tras = refrescar) => admin && x.tipo.startsWith("aviso_") && [undefined, null, "revisado"].includes(aclarado(x)?.tipo) && h("button.liso", { onclick: async () => {
  const motivo = prompt("¿Por qué era un error? Dejará de contar en sus avisos, y el motivo quedará escrito en el historial:");
  if (motivo) try { await api(`/lockes/${datos.locke.id}/revisar`, { aviso: x.id, motivo, error: true }); tras(); } catch (e) { alert(e.message); }
} }, "Era un error");
/** Todos los avisos de alguien desde que empezó el locke, también los que ya no salen en el historial. */
async function verAvisos(j) {
  const cuerpo = h("div.caja", {}, h("p.suave", {}, "Cargando…")), tras = () => { refrescar(); poner(); };
  const pie = ({ tipo, momento, por, motivo }) => h("small", {}, tipo === "repetido" ? `Aclarado por ${por}: el primero era un repetido. No cuenta.` : `${tipo === "revisado" ? "Revisado" : "Era un error, no cuenta. Lo dice"} ${tipo === "revisado" ? "por " : ""}${por}, el ${cuando(momento)}: ${motivo}`);
  async function poner() {
    try {
      const l = await api(`/lockes/${id}/avisos/${j.id}`), nuevos = l.filter(x => !x.cierre).length, total = l.filter(x => !x.cierre || x.cierre.tipo === "revisado").length;
      cuerpo.replaceChildren(h("p", {}, h("b.num", {}, total), total === 1 ? " aviso en todo el locke" : " avisos en todo el locke", nuevos ? [", ", h("b.num", {}, nuevos), " sin revisar."] : total ? total === 1 ? ", ya revisado." : ", todos revisados." : "."),
        l.length ? h("ul.sucesos.de-avisos", {}, l.map(x => h("li" + (x.cierre && x.cierre.tipo !== "revisado" ? ".nulo" : ""), {}, h("span" + (x.cierre ? "" : ".aviso"), {}, FRASE[x.tipo]?.(x.datos).replace(/^./, c => c.toUpperCase()) || x.tipo), h("small.num", {}, cuando(x.momento)), x.cierre && pie(x.cierre), h("div.fila", {}, aclarar(x, tras), revisar(x, tras), descartar(x, tras)))))
          : h("p.suave", {}, "Nunca ha tenido ninguno."));
    } catch (e) { cuerpo.replaceChildren(h("p.error", {}, e.message)); }
  }
  ficha.replaceChildren(h("div.ficha", {}, h("h2", {}, `Avisos de ${j.nombre}`), cuerpo, h("button", { onclick: () => ficha.close() }, "Cerrar")));
  ficha.showModal(); await poner();
}
const dia = t => new Date(t * 1000).toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" }).replace(/^./, c => c.toUpperCase()), hora = t => new Date(t * 1000).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
const SIGNO = { devuelto: "↺", torneo: "⚔\uFE0E", torneo_abre: "⚔\uFE0E", torneo_plazo: "⚔\uFE0E", torneo_apunta: "⚔\uFE0E", torneo_sale: "✕", descartado: "✕", torneo_gana: "★", torneo_cancelado: "✕", empieza: "▶", medalla: "★", intercambio: "⇄", anulado: "✕", revisado: "✓", reinicio: "↺" };
const senal = x => x.datos.especie && x.tipo !== "anulado" ? sprite(x.datos.especie, x.tipo === "muerte" || x.tipo === "aviso_muerto_usado", x.datos.shiny)
  : h("span.signo" + (x.tipo === "medalla" || x.tipo === "torneo_gana" ? ".oro" : x.tipo.startsWith("aviso_") ? ".mal" : ""), { "aria-hidden": "true" }, SIGNO[x.tipo] || "!");
const historial = () => datos.historial.length ? h("div.panel", {}, h("ul.sucesos", {}, datos.historial.map((x, i, l) => h("li" + (i && dia(l[i - 1].momento) === dia(x.momento) ? "" : ".dia"), { "data-dia": dia(x.momento) }, senal(x),
  h("span" + (esAviso(x) ? ".aviso" : ""), {}, h("b" + color(x.usuario), {}, datos.jugadores.find(j => j.id === x.usuario)?.nombre || "Alguien"), " ", (FRASE[x.tipo] || (() => x.tipo))(x.datos), x.tipo.startsWith("aviso_") && aclarado(x) && ` (${CIERRE[aclarado(x).tipo]})`, " ", aclarar(x), " ", revisar(x), " ", descartar(x)), h("small.num", {}, hora(x.momento))))))
  : h("p.panel.vacia", {}, "Aquí quedará escrito todo lo que pase.");

const torneos = () => pestanaTorneos({ h, api, id, admin, ficha, color, fecha: soloDia, limite, sprite, nombre: m => m.mote || especie(m.especie), refrescar: refrescarYa, chapa: (u, n) => h("span.chapa" + color(u), {}, n),
  showdown: (j, equipo) => verShowdown({ ...j, gen: datos.jugadores.find(x => x.id === j.id)?.gen ?? null }, equipo).catch(x => alert(x.message)) }, datos);
let calc = null;
const danos = () => { calc ??= calculadora({ h, T, sprite, datos: () => datos, saber, vivo: (u, m) => !muerto(u, m.uid), nombre: unMon, cajas: async u => (await api(`/lockes/${id}/cajas/${u}`)).flatMap(x => x.mons) }); calc.actualiza(); return calc.nodo; };
const PESTANAS = { rutas: ["Rutas", rutas], huevos: ["Huevos", huevos], cajas: ["Cajas", cajas], cementerio: ["Cementerio", cementerio], intercambios: ["Intercambios", intercambios], niveles: ["Niveles máximos", niveles], calculadora: ["Calculadora", danos], torneos: ["Torneos", torneos], historial: ["Historial", historial] };

// --- chat ---
const lista = h("ul.chat", { "aria-live": "polite", "aria-label": "Mensajes" }), errChat = h("p.error", { role: "alert" }), escribe = h("input", { maxLength: 400, placeholder: "Mensaje o @alguien", "aria-label": "Mensaje", autocomplete: "off", enterKeyHint: "send" }), sugiere = h("div.sugiere", { role: "listbox", "aria-label": "Mencionar a", hidden: true });
const manda = async d => { errChat.textContent = ""; try { await api(`/lockes/${id}/chat`, d); await cargar(); return true; } catch (e) { errChat.textContent = e.message; } };
const chat = h("section.panel.charla", {}, h("h2", {}, "Chat"), lista, h("form.fila.escribir", { onsubmit: async ev => {
  ev.preventDefault();
  const t = escribe.value.trim(), b = ev.target.lastChild;
  if (!t || b.disabled) return;
  b.disabled = true;
  if (await manda({ texto: t })) { escribe.value = ""; lista.scrollTop = lista.scrollHeight; }
  b.disabled = false;
} }, escribe, h("button.principal", { type: "submit" }, "Enviar")), sugiere, errChat);
const gente = () => [...new Set([...datos.jugadores, ...datos.mensajes.map(m => ({ id: m.usuario, nombre: m.nombre }))].filter(j => j.id !== datos.yo).map(j => j.nombre))];
const miNombre = () => (datos.jugadores.find(j => j.id === datos.yo) || datos.mensajes.find(m => m.usuario === datos.yo))?.nombre;
/** Al escribir una @ salen los nombres: se tocan, o se eligen con las flechas y Tab o Intro. */
let elegida = 0;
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
/** Si te mencionan y el chat no se ve, el mensaje sale encima. */
const suelta = h("div.recuerdo.mencion.suelta", { role: "status", hidden: true, onclick: () => { suelta.hidden = true; chat.scrollIntoView({ block: "center", behavior: "smooth" }); } });
let relojSuelta = 0;
function avisaMencion(m) {
  const r = lista.getBoundingClientRect();
  if (r.height && r.bottom > 60 && r.top < innerHeight - 60) return;
  suelta.replaceChildren(h("span.icono", { "aria-hidden": "true" }, "💬"), h("b", {}, `${m.nombre} en el chat`), h("span", {}, m.texto)); suelta.hidden = false;
  clearTimeout(relojSuelta); relojSuelta = setTimeout(() => suelta.hidden = true, 12000);
}
let puestos = null;
function pintarChat() {
  const clave = datos.mensajes.map(m => m.id).join();
  alLeer(datos.mensajes.at(-1)?.id || 0);
  if (clave === puestos) return;                     // sin tocar nada si no hay novedades: no se pierde por dónde ibas leyendo
  const abajo = puestos === null || lista.scrollHeight - lista.scrollTop - lista.clientHeight < 40;
  const ya = Number(puestos?.split(",").at(-1)), yo = miNombre(), nombres = [...gente(), yo].filter(Boolean), partes = new Map(datos.mensajes.map(m => [m, trozos(m.texto, nombres)])), paraMi = m => m.usuario !== datos.yo && esPara(partes.get(m), yo);
  if (puestos !== null) { const m = datos.mensajes.findLast(m => m.id > ya && paraMi(m)); if (m) avisaMencion(m); }
  puestos = clave;
  lista.replaceChildren(...(datos.mensajes.length ? datos.mensajes.map(m => h("li" + (m.usuario === datos.yo ? ".mio" : paraMi(m) ? ".para-mi" : ""), {}, h("div", {}, h("b" + color(m.usuario), {}, m.nombre), " ", h("small.num", {}, cuando(m.momento)),
    (admin || m.usuario === datos.yo) && h("button.liso", { "aria-label": `Borrar el mensaje de ${m.nombre}`, onclick: () => confirm("¿Borrar este mensaje?") && manda({ borrar: m.id }) }, "Borrar")), h("p", {}, partes.get(m).map(([t, a]) => a ? h("b.arroba", {}, t) : t))))
    : [h("li.suave", {}, "Aún no hay mensajes. Escribe el primero.")]));
  if (abajo) lista.scrollTop = lista.scrollHeight;
}

const porContestar = () => datos.intercambios.filter(x => x.a === datos.yo && x.estado === "propuesto").length, PENDIENTE = { intercambios: porContestar, torneos: () => pendientes(datos) };
function pintarLocke() {
  const ya = datos.jugadores.filter(j => j.conectado).length, dato = (x, t) => h("span", {}, h("b.num", {}, x), " ", t);
  portada.replaceChildren(h("div", {}, volver?.(), h("h1", {}, datos.locke.nombre), h("p.cifras", {}, dato(datos.jugadores.length, datos.jugadores.length === 1 ? "jugador" : "jugadores"), dato(ya, "jugando ahora"),
    dato(datos.encuentros.filter(e => e.capturado).length, "capturados"), dato(datos.muertes.length, datos.muertes.length === 1 ? "muerto" : "muertos"))), botones && h("div.fila", {}, botones(datos)));
  const lado = zona.querySelector(".jugadores")?.scrollLeft || 0;       // en el móvil se pasan de lado a lado: que no salte al actualizarse
  zona.replaceChildren(
    ...[!datos.locke.comun && !datos.locke.roms && h("p.panel.error", {}, "A este locke le falta la ROM. El administrador puede subirla desde la lista de lockes."),
    datos.jugadores.length ? h("div.jugadores", {}, datos.jugadores.map(tarjetaJugador)) : h("p.panel.vacia", {}, "Este locke todavía no tiene jugadores.")].filter(Boolean));
  if (lado) zona.querySelector(".jugadores")?.scrollTo({ left: lado, behavior: "instant" });
  const x = pestanas.scrollLeft;
  pestanas.replaceChildren(...Object.entries(PESTANAS).filter(([k]) => k !== "intercambios" || datos.locke.intercambios || datos.intercambios.length || admin).map(([k, [t]]) => h("button", { role: "tab", "aria-selected": String(k === pestana), onclick: () => { pestana = k; pintarLocke(); } }, t, PENDIENTE[k]?.() > 0 && h("span.cuenta", { "aria-label": `${PENDIENTE[k]()} por contestar` }, PENDIENTE[k]()))));
  pestanas.scrollLeft = x;
  if (puesta !== pestana) { puesta = pestana; const a = pestanas.querySelector("[aria-selected=true]"); a && (pestanas.scrollLeft = a.offsetLeft - 40); }
  bola.pon();
  // La calculadora es siempre la misma, y lo que no ha cambiado se deja quieto: rehacerlo cortaría lo que se esté eligiendo o moviendo. Las cajas se rellenan después, así que van siempre
  const nueva = PESTANAS[pestana][1](), vieja = hoja.firstChild;
  if (vieja !== nueva && (pestana === "cajas" || !vieja?.isEqualNode(nueva))) {
    const iba = hoja.dataset.de === pestana ? [...hoja.querySelectorAll(".tabla")].map(t => t.scrollLeft) : [];
    hoja.replaceChildren(nueva); hoja.dataset.de = pestana;
    hoja.querySelectorAll(".tabla").forEach((t, i) => iba[i] && t.scrollTo({ left: iba[i], behavior: "instant" }));
  }
  chat.hidden = false;
  pintarChat();
  repasarFicha();
}

const portada = h("div.portada"), zona = h("div.locke"), pestanas = h("div.pestanas", { role: "tablist" }), hoja = h("div.hoja"), directo = visor(h, { id, cabeceras, alCambiar: n => {
  if (cerrada) return;
  if (n > 1) { if (portada.nextSibling !== directo.nodo) portada.after(directo.nodo); }        // con varias hace falta todo el ancho
  else if (lateral.firstChild !== directo.nodo) lateral.prepend(directo.nodo);
  pintarLocke();
} }), lateral = h("div.lateral", {}, directo.nodo, chat);
let puesta = pestana;
const bola = barra(h, pestanas, "Moverse por las secciones");
const nodo = h("div.locke.todo", {}, portada, zona, lateral, h("div.locke.resto", {}, h("div.navega", {}, pestanas, bola.nodo), hoja), ficha, suelta);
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
return { nodo, ficha, cargar, refrescar, datos: () => datos, cerrar() { cerrada = true; directo.cerrar(); bola.cerrar(); clearInterval(reloj_); ficha.close(); } };
}

// Todo el texto que viene de fuera se pinta con nodos de texto, nunca como HTML.
const $ = s => document.querySelector(s);
const vista = $("#vista"), ficha = $("#ficha");
let yo = null, T = null, directo = null, pestana = "rutas", cajasDe = null, datos = null, turno = 0;

function h(tipo, props, ...hijos) {
  const [t, ...cl] = tipo.split("."), e = document.createElement(t);
  if (cl.length) e.className = cl.join(" ");
  for (const [k, v] of Object.entries(props || {}))
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k in e) e[k] = v; else e.setAttribute(k, v);
  e.append(...hijos.flat(9).filter(x => x !== null && x !== undefined && x !== false));
  return e;
}

async function api(ruta, datos, extra) {
  const r = await fetch("/api" + ruta, {
    method: datos === undefined ? "GET" : "POST", headers: { "X-Sincrolocke": "1", ...(datos === undefined ? {} : { "Content-Type": "application/json" }) },
    body: datos === undefined ? undefined : JSON.stringify(datos), ...extra });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (r.status === 401 && yo) { yo = null; pintar(); }
    throw Error(d.error || "El servidor no responde bien. Prueba otra vez.");
  }
  return d;
}

const mostrar = (...x) => vista.replaceChildren(...x.flat().filter(Boolean));
const formulario = (campos, boton, hacer) => {
  const err = h("p.error", { role: "alert" }), b = h("button.principal", { type: "submit" }, boton);
  return h("form.panel", { onsubmit: async ev => {
    ev.preventDefault(); err.textContent = ""; b.disabled = true;
    try { await hacer(new FormData(ev.target), t => b.textContent = t); }
    catch (x) { err.textContent = x.message; }
    b.disabled = false; b.textContent = boton;
  } }, campos, err, b);
};
const campo = (texto, props, nota) => h("label", {}, texto, h("input", { required: true, ...props }), nota && h("small", {}, nota));

const especie = n => T.especies[n] || "¿?";
const lugar = n => T.lugares[n] || (n >= 2000 ? "Intercambio o regalo" : "Lugar desconocido");
const sprite = (n, muerto, shiny) => h("img.sprite" + (muerto ? ".muerto" : ""), {
  src: `https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/${shiny ? "shiny/" : ""}${n}.png`, alt: "", loading: "lazy", width: 64, height: 64 });
const cuando = t => new Date(t * 1000).toLocaleString("es-ES", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const reloj = s => `${Math.floor(s / 3600)} h ${String(Math.floor(s / 60) % 60).padStart(2, "0")} min`;
const bits = n => { let c = 0; for (; n; n &= n - 1) c++; return c; };

// --- entrada ---
function pantallaEntrar(nueva = location.hash.startsWith("#invitacion")) {
  const claves = { type: "password", name: "clave", minLength: nueva ? 10 : 1, maxLength: 200, autocomplete: nueva ? "new-password" : "current-password" };
  mostrar(h("div.estrecho", {}, formulario([
    h("h1", {}, nueva ? "Crea tu cuenta" : "Entra en Sincrolocke"),
    campo("Usuario", { name: "usuario", autocomplete: "username", maxLength: 20 }, nueva && "Letras, números y guiones. Es el nombre que verán los demás."),
    campo("Contraseña", claves, nueva && "Al menos 10 caracteres. No reutilices la de otra web.")],
    nueva ? "Crear cuenta" : "Entrar", async f => {
      yo = await api(nueva ? "/registro" : "/entrar", { usuario: f.get("usuario").trim(), clave: f.get("clave") });
      if (nueva || location.hash.startsWith("#invitacion")) history.replaceState(null, "", "/");
      pintar();
    }),
    h("div.panel.otra", {}, h("span", {}, nueva ? "¿Ya tienes cuenta?" : "¿Aún no tienes cuenta?"), h("button", { onclick: () => pantallaEntrar(!nueva) }, nueva ? "Entrar" : "Crear cuenta"))));
}

// --- lista de lockes ---
const cuantos = n => n === 1 ? "1 jugador" : `${n} jugadores`;
const plazas = n => n === null ? "" : n === 0 ? " · No quedan plazas" : n === 1 ? " · Queda 1 plaza" : ` · Quedan ${n} plazas`;
let ahoraNo = false;                       // ha dicho que no a la pregunta: el locke público sigue en la lista

function invitacion(p, grande) {
  const err = h("p.error", { role: "alert" }), b = h("button.principal", { disabled: p.plazas === 0, onclick: async () => {
    err.textContent = ""; b.disabled = true;
    try { await api(`/lockes/${p.id}/unirse`, {}); await pantallaLockes(p.nombre); }
    catch (e) { err.textContent = e.message; b.disabled = false; }
  } }, grande ? "Sí, entrar" : "Entrar en este locke");
  return h("section.panel", {}, h(grande ? "h1" : "h2", {}, grande ? `¿Quieres entrar en ${p.nombre}?` : p.nombre),
    h("p.suave", {}, `Locke público · ${cuantos(p.jugadores)}${plazas(p.plazas)}`), err,
    h("div.fila.botones", {}, b, grande && h("button", { onclick: () => { ahoraNo = true; pantallaLockes(); } }, "Ahora no")));
}

const comoJugar = () => h("section.caja", {}, h("h2", {}, "Cómo jugar"), h("p.suave", {}, "Elige uno de los dos caminos. Puedes cambiar cuando quieras: tu partida pasa de uno a otro, pero guarda antes desde el menú del juego."),
  h("div.caminos", {},
    h("section.panel", {}, h("h3", {}, "En Windows, con melonDS"), h("p.suave", {}, "Instalas el emulador en tu ordenador y lo abres con nuestro lanzador."),
      h("ol.pasos", {},
        h("li", {}, "Descarga el lanzador y melonDS. Pon el lanzador en una carpeta para él."),
        h("li", {}, "Abre el lanzador y entra con esta misma cuenta."),
        h("li", {}, "Elige el locke, indica dónde están melonDS y tu HeartGold en español (.nds) y pulsa «Jugar».")),
      h("div.fila.botones", {}, h("a.boton", { href: "/api/lanzador" }, "Descargar el lanzador"), h("a.boton.claro", { href: "https://melonds.kuribo64.net/downloads.php", rel: "noopener", target: "_blank" }, "Descargar melonDS"))),
    h("section.panel", {}, h("h3", {}, "En el navegador"), h("p.suave", {}, "iPhone, Android u ordenador, sin instalar ningún emulador."),
      h("ol.pasos", {},
        h("li", {}, "Pulsa el botón de abajo. En iPhone, ábrelo con Safari y pulsa Compartir → Añadir a pantalla de inicio."),
        h("li", {}, "Entra con esta misma cuenta."),
        h("li", {}, "Elige tu HeartGold en español (.nds), que no sale de tu dispositivo, y pulsa «Jugar».")),
      h("div.fila.botones", {}, h("a.boton", { href: "/jugar/" }, "Jugar en el navegador")))));

async function pantallaLockes(dentro) {
  const mio = turno, [l, pub] = await Promise.all([api("/lockes"), api("/publicos")]);
  if (mio !== turno) return;
  if (!l.length && pub.length && !ahoraNo) return mostrar(h("div.estrecho", {}, pub.map(p => invitacion(p, true))));
  mostrar(
    h("h1", {}, dentro ? `Ya estás en ${dentro}` : "Lockes"),
    l.length ? h("ul.lockes", {}, l.map(x => h("li", {}, h("a", { href: "#locke=" + x.id }, h("b", {}, x.nombre),
      h("span.suave", {}, !x.final_sha && !x.roms ? "Falta la ROM" : cuantos(x.jugadores))))))
      : !pub.length && h("p.panel.vacia", {}, yo.admin ? "Todavía no hay ningún locke. Crea el primero aquí abajo." : `Todavía no estás en ningún locke. Dile al administrador que añada a ${yo.nombre}.`),
    pub.filter(p => !l.some(x => x.id === p.id)).map(p => invitacion(p)),
    comoJugar(),
    yo.admin && nuevoLocke(l.filter(x => !x.final_sha && !x.roms)));
}

async function subirRoms(id, original, randomizadas, estado, comun) {
  for (const [i, b] of randomizadas.entries()) {
    const cual = randomizadas.length > 1 ? ` ${i + 1} de ${randomizadas.length}` : "";
    estado(`Comparando la ROM${cual}…`);
    const p = await new Promise((si, no) => {
      const w = new Worker("/parche.js", { type: "module" });
      w.onmessage = e => { w.terminate(); e.data.ok ? si(e.data.ok) : no(Error(`${b.name}: ${e.data.error}`)); };
      w.onerror = () => { w.terminate(); no(Error("No se han podido comparar las ROM.")); };
      w.postMessage([original, b]);
    });
    estado(`Subiendo la ROM${cual}…`);
    await api(`/lockes/${id}/${comun ? "parche" : "roms"}`, undefined, { method: comun ? "PUT" : "POST", body: p.parche,
      headers: { "X-Sincrolocke": "1", "X-Base": p.base, "X-Final": p.final, "X-Tam": String(p.tam), "X-Gen": String(p.gen) } });
  }
}

function nuevoLocke(sinRom) {
  let id = null;
  return formulario([
    h("h2", {}, "Crear un locke"),
    campo("Nombre", { name: "nombre", maxLength: 40, value: sinRom[0]?.nombre || "" }),
    h("div.fila", {}, campo("HeartGold original", { type: "file", name: "a", accept: ".nds" }), campo("HeartGold randomizadas", { type: "file", name: "b", accept: ".nds", multiple: true })),
    h("small", {}, "Elige una randomizada por jugador y cada uno recibirá la suya al azar. Si eliges solo una, todos jugarán la misma."),
    h("small", {}, "Las ROM no salen de tu ordenador: solo se suben las diferencias con la original. Cada jugador las aplica sobre su propia HeartGold."),
    h("label.casilla", {}, h("input", { type: "checkbox", name: "bolas", checked: true }), "Los encuentros cuentan solo desde que el jugador tiene Poké Balls"),
    h("label.casilla", {}, h("input", { type: "checkbox", name: "publico" }), "Público: quien tenga cuenta puede entrar sin que le añadas")],
    "Crear locke", async (f, estado) => {
      const b = f.getAll("b");
      id ??= sinRom.find(x => x.nombre === f.get("nombre").trim() && !!x.desde_bolas === f.has("bolas"))?.id
        ?? (await api("/lockes", { nombre: f.get("nombre"), desde_bolas: f.has("bolas"), publico: f.has("publico") })).id;
      await subirRoms(id, f.get("a"), b, estado, b.length === 1);
      location.hash = "locke=" + id;
    });
}

// --- quién está en el locke ---
async function verMiembros() {
  const id = datos.locke.id, err = h("p.error", { role: "alert" });
  const { cuentas, libres, comun, publico } = await api(`/lockes/${id}/miembros`);
  const sin = cuentas.filter(u => u.dentro && !u.rom).length;
  ficha.replaceChildren(h("div.ficha", {}, h("h2", {}, "Jugadores del locke"),
    h("label.casilla", {}, h("input", { type: "checkbox", checked: publico, onchange: async ev => {
      const c = ev.target; err.textContent = ""; c.disabled = true;
      try { await api(`/lockes/${id}/publico`, { publico: c.checked }); } catch (e) { c.checked = !c.checked; err.textContent = e.message; }
      c.disabled = false;
    } }), h("span", {}, h("b", {}, "Locke público"), h("br"), h("small", {}, "Quien tenga cuenta puede entrar solo mientras queden ROM. Si sacas a alguien, no podrá volver sin ti."))),
    h("p.suave", {}, "Marca quién juega. Solo ellos podrán ver el locke y enviar su partida."),
    h("div.miembros", {}, cuentas.map(u => h("label.casilla", {}, h("input", { type: "checkbox", checked: !!u.dentro, onchange: async ev => {
      const c = ev.target; err.textContent = ""; c.disabled = true;
      try { await api(`/lockes/${id}/miembros`, { usuario: u.id, dentro: c.checked }); refrescar(); await verMiembros(); }
      catch (e) { c.checked = !c.checked; c.disabled = false; err.textContent = e.message; }
    } }), u.nombre, !comun && !!u.dentro && !u.rom && h("span.aviso", {}, "sin ROM")))),
    cuentas.length < 2 && h("p.suave", {}, `Aún no hay más cuentas. Pasa ${location.origin} a tus amigos para que creen la suya.`),
    h("p.suave", {}, comun ? "Todos juegan la misma ROM." : sin ? `Faltan ROM para ${sin === 1 ? "1 jugador" : `${sin} jugadores`}. Añádelas aquí abajo.` : libres === 1 ? "Queda 1 ROM libre." : `Quedan ${libres} ROM libres.`),
    err, h("button", { onclick: () => ficha.close() }, "Listo"),
    !comun && h("details", {}, h("summary", {}, "Añadir más ROM"), formulario([
      campo("HeartGold original", { type: "file", name: "a", accept: ".nds" }), campo("HeartGold randomizadas", { type: "file", name: "b", accept: ".nds", multiple: true })],
      "Añadir", async (f, estado) => { await subirRoms(id, f.get("a"), f.getAll("b"), estado, false); refrescar(); await verMiembros(); }))));
  if (!ficha.open) ficha.showModal();
}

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
  return yo.admin && h("button.liso", { title: "Anular", onclick: async () => {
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
    h("div.equipo", {}, [...Array(6)].map((_, i) => e?.equipo[i] ? tarjetaMon(j.id, e.equipo[i]) : h("div.mon.vacio", {}))),
    !j.rom && datos.locke.roms > 0 && h("p.aviso", {}, "Todavía no tiene ROM asignada"),
    h("div.fila.botones", {}, h("button", { onclick: () => { pestana = "cajas"; cajasDe = j.id; pintarLocke(); } }, "Ver cajas"),
      e?.equipo.length > 0 && h("button", { onclick: () => verShowdown(j).catch(x => alert(x.message)) }, "Exportar a Showdown")));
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
  aviso_atras: d => `ha vuelto atrás en el tiempo: de ${reloj(d.de)} a ${reloj(d.a)}. Ha cargado un estado o una partida anterior`,
  aviso_hueco: d => `ha jugado ${Math.round((d.a - d.de) / 60)} min sin el lanzador abierto`,
  aviso_otra_partida: d => `ha cambiado a otra partida distinta (${d.nombre})`,
  aviso_muerto_usado: d => `ha sacado a combatir a ${d.mote || especie(d.especie)}, que estaba muerto`,
  aviso_captura_extra: d => `ha capturado en ${lugar(d.lugar)} un Pokémon que no era el primero`,
  aviso_trucos: () => "tiene activados los trucos de melonDS",
};
const aclarado = x => datos.historial.some(y => y.tipo === "repetido" && y.datos.aviso === x.id);
const esAviso = x => x.tipo.startsWith("aviso_") && !aclarado(x);
const aclarar = x => yo.admin && x.tipo === "aviso_captura_extra" && !aclarado(x) && h("button.liso", { onclick: async () => {
  if (!confirm("¿El primero de esa ruta era de una línea evolutiva que ya tenía? El servidor lo comprobará, y quedará escrito en el historial que lo confirmas tú.")) return;
  try { await api(`/lockes/${datos.locke.id}/repetido`, { aviso: x.id }); refrescar(); } catch (e) { alert(e.message); }
} }, "Era un repetido");
const historial = () => datos.historial.length ? h("div.panel", {}, h("ul.sucesos", {}, datos.historial.map(x => h("li", {}, h("small.num", {}, cuando(x.momento)),
  h("span" + (esAviso(x) ? ".aviso" : ""), {}, h("b", {}, datos.jugadores.find(j => j.id === x.usuario)?.nombre || "Alguien"), " ", (FRASE[x.tipo] || (() => x.tipo))(x.datos), x.tipo.startsWith("aviso_") && aclarado(x) && " (aclarado: el primero era un repetido)", " ", aclarar(x))))))
  : h("p.panel.vacia", {}, "Aquí quedará escrito todo lo que pase.");

const PESTANAS = { rutas: ["Rutas", rutas], cementerio: ["Cementerio", cementerio], cajas: ["Cajas", cajas], historial: ["Historial", historial] };

function pintarLocke() {
  mostrar(
    h("div.fila.entre", {}, h("h1", {}, datos.locke.nombre), h("div.fila", {}, yo.admin && h("button.principal", { onclick: () => verMiembros().catch(e => alert(e.message)) }, "Añadir jugadores"), h("a", { href: "#" }, "Todos los lockes"))),
    !datos.locke.comun && !datos.locke.roms && h("p.panel.error", {}, "A este locke le falta la ROM. El administrador puede subirla desde la lista de lockes."),
    datos.jugadores.length ? h("div.jugadores", {}, datos.jugadores.map(tarjetaJugador)) : h("p.panel.vacia", {}, "Este locke todavía no tiene jugadores."),
    h("div.pestanas", { role: "tablist" }, Object.entries(PESTANAS).map(([k, [t]]) => h("button", { role: "tab", "aria-selected": String(k === pestana), onclick: () => { pestana = k; pintarLocke(); } }, t))),
    PESTANAS[pestana][1]());
}

let espera = null, pedido = false;
async function refrescar() {
  if (espera) { pedido = true; return; }
  espera = setTimeout(() => { espera = null; if (pedido) { pedido = false; refrescar(); } }, 1500);
  const id = datos?.locke.id, mio = turno;
  try { const d = await api("/lockes/" + id); if (mio === turno) { datos = d; pintarLocke(); } } catch { /* EventSource volverá a avisar */ }
}

async function pantallaLocke(id) {
  const mio = turno, d = await api("/lockes/" + id);
  if (mio !== turno) return;
  datos = d; pintarLocke();
  directo = new EventSource(`/api/lockes/${id}/directo`);
  directo.onmessage = refrescar;
  directo.onopen = refrescar;
}

// --- navegación ---
async function pintar() {
  turno++; directo?.close(); directo = null; datos = null;
  $("#cabecera").replaceChildren(h("a.marca", { href: "#" }, h("img", { src: "/icono.svg", alt: "" }), "Sincrolocke"), h("span.hueco", {}),
    ...(yo ? [h("span.suave", {}, yo.nombre), h("button.liso", { onclick: async () => { await api("/salir", {}); yo = null; ahoraNo = false; pintar(); } }, "Salir")] : []));
  if (!yo) return pantallaEntrar();
  const id = Number(new URLSearchParams(location.hash.slice(1)).get("locke"));
  try { await (id ? pantallaLocke(id) : pantallaLockes()); }
  catch (e) { if (yo) mostrar(h("p.panel.error", {}, e.message)); }
}
addEventListener("hashchange", () => { ficha.close(); pintar(); });
ficha.addEventListener("click", e => { if (e.target === ficha) ficha.close(); });
setInterval(() => datos && !document.hidden && refrescar(), 30000);
T = await (await fetch("/tablas.json")).json();
yo = await api("/yo").catch(() => null);
pintar();

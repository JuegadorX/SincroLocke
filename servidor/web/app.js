// Todo el texto que viene de fuera se pinta con nodos de texto, nunca como HTML.
import { h, vistaLocke } from "/locke.js";
import { botonVersion, novedades, version } from "/novedades.js";

const $ = s => document.querySelector(s);
const vista = $("#vista");
let yo = null, T = null, directo = null, locke = null, turno = 0;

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

const mostrar = (...x) => { document.body.classList.toggle("entrada", !yo); vista.replaceChildren(...x.flat().filter(Boolean)); };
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

// --- entrada ---
function pantallaEntrar(nueva = location.hash.startsWith("#invitacion")) {
  const claves = { type: "password", name: "clave", minLength: nueva ? 10 : 1, maxLength: 200, autocomplete: nueva ? "new-password" : "current-password" };
  mostrar(h("div.estrecho", {}, h("div.lema", {}, h("img", { src: "/icono.svg", alt: "" }), h("b", {}, "Sincrolocke"), h("p", {}, "El locke con tus amigos, en tiempo real y sin trampas.")), formulario([
    h("h1", {}, nueva ? "Crea tu cuenta" : "Entra con tu cuenta"),
    campo("Usuario", { name: "usuario", autocomplete: "username", maxLength: 20 }, nueva && "Letras, números y guiones. Es el nombre que verán los demás."),
    campo("Contraseña", claves, nueva && "Al menos 10 caracteres. No reutilices la de otra web.")],
    nueva ? "Crear cuenta" : "Entrar", async f => {
      yo = await api(nueva ? "/registro" : "/entrar", { usuario: f.get("usuario").trim(), clave: f.get("clave") });
      if (nueva || location.hash.startsWith("#invitacion")) history.replaceState(null, "", "/");
      pintar();
    }),
    h("div.panel.otra", {}, h("span", {}, nueva ? "¿Ya tienes cuenta?" : "¿Aún no tienes cuenta?"), h("button", { onclick: () => pantallaEntrar(!nueva) }, nueva ? "Entrar" : "Crear cuenta")), version && h("small.pie", {}, `v${version}`)));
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
    h("section.panel.camino", {}, h("h3", {}, "En Windows, con melonDS"), h("p.suave", {}, "Instalas el emulador en tu ordenador y lo abres con nuestro lanzador."),
      h("ol.pasos", {},
        h("li", {}, "Descarga el lanzador y melonDS. Pon el lanzador en una carpeta para él."),
        h("li", {}, "Abre el lanzador y entra con esta misma cuenta."),
        h("li", {}, "Elige el locke, indica dónde están melonDS y tu HeartGold en español (.nds) y pulsa «Jugar».")),
      h("div.fila.botones", {}, h("a.boton", { href: "/api/lanzador" }, "Descargar el lanzador"), h("a.boton.claro", { href: "https://melonds.kuribo64.net/downloads.php", rel: "noopener", target: "_blank" }, "Descargar melonDS"))),
    h("section.panel.camino", {}, h("h3", {}, "En el navegador"), h("p.suave", {}, "iPhone, Android u ordenador, sin instalar ningún emulador."),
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
      h("span", {}, !x.final_sha && !x.roms ? "Falta la ROM" : cuantos(x.jugadores))))))
      : !pub.length && h("p.panel.vacia", {}, yo.admin ? "Todavía no hay ningún locke. Crea el primero aquí abajo." : `Todavía no estás en ningún locke. Dile al administrador que añada a ${yo.nombre}.`),
    pub.filter(p => !l.some(x => x.id === p.id)).map(p => invitacion(p)),
    comoJugar(),
    yo.admin && h("details.crear", { open: !l.length || l.some(x => !x.final_sha && !x.roms) }, h("summary", {}, "Crear un locke"), nuevoLocke(l.filter(x => !x.final_sha && !x.roms))));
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
  const { ficha, refrescar } = locke, id = locke.datos().locke.id, err = h("p.error", { role: "alert" });
  const { cuentas, libres, comun, publico } = await api(`/lockes/${id}/miembros`);
  const sin = cuentas.filter(u => u.dentro && !u.rom).length;
  const cambios = !!locke.datos().locke.intercambios;
  ficha.replaceChildren(h("div.ficha", {}, h("h2", {}, "Jugadores del locke"),
    h("label.casilla", {}, h("input", { type: "checkbox", checked: publico, onchange: async ev => {
      const c = ev.target; err.textContent = ""; c.disabled = true;
      try { await api(`/lockes/${id}/publico`, { publico: c.checked }); } catch (e) { c.checked = !c.checked; err.textContent = e.message; }
      c.disabled = false;
    } }), h("span", {}, h("b", {}, "Locke público"), h("br"), h("small", {}, "Quien tenga cuenta puede entrar solo mientras queden ROM. Si sacas a alguien, no podrá volver sin ti."))),
    h("label.casilla", {}, h("input", { type: "checkbox", checked: cambios, onchange: async ev => {
      const c = ev.target; err.textContent = ""; c.disabled = true;
      try { await api(`/lockes/${id}/intercambios`, { intercambios: c.checked }); refrescar(); } catch (e) { c.checked = !c.checked; err.textContent = e.message; }
      c.disabled = false;
    } }), h("span", {}, h("b", {}, "Permitir intercambios"), h("br"), h("small", {}, "Los jugadores pueden cambiarse Pokémon desde la pestaña Intercambios."))),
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

// --- un locke ---
async function pantallaLocke(id) {
  const mio = turno, v = vistaLocke({ id, api, T, admin: !!yo.admin,
    botones: () => [yo.admin && h("button.principal", { onclick: () => verMiembros().catch(e => alert(e.message)) }, "Añadir jugadores"), h("a.boton.claro", { href: "#" }, "Todos los lockes")] });
  try { await v.cargar(); } catch (e) { v.cerrar(); throw e; }
  if (mio !== turno) return v.cerrar();
  locke = v; mostrar(v.nodo);
  directo = new EventSource(`/api/lockes/${id}/directo`);
  directo.onmessage = directo.onopen = v.refrescar;
}

// --- navegación ---
function botonTema() {
  const raiz = document.documentElement.classList, b = h("button.liso.tema", { onclick: () => { raiz.toggle("claro"); try { localStorage.setItem("tema", raiz.contains("claro") ? "claro" : "oscuro"); } catch { /* valdrá hasta recargar */ } pon(); } });
  const pon = () => { const claro = raiz.contains("claro"); b.textContent = claro ? "☾\uFE0E" : "☀\uFE0E"; b.title = claro ? "Modo oscuro" : "Modo claro"; b.setAttribute("aria-label", b.title); };
  pon(); return b;
}
async function pintar() {
  turno++; directo?.close(); directo = null; locke?.cerrar(); locke = null;
  $("#cabecera").replaceChildren(h("a.marca", { href: "#" }, h("img", { src: "/icono.svg", alt: "" }), "Sincrolocke"), ...[botonVersion(h, () => { location.hash = "novedades"; })].filter(Boolean), h("span.hueco", {}), botonTema(),
    ...(yo ? [h("span.suave", {}, yo.nombre), h("button.liso", { onclick: async () => { await api("/salir", {}); yo = null; ahoraNo = false; pintar(); } }, "Salir")] : []));
  if (!yo) return pantallaEntrar();
  if (location.hash === "#novedades") { mostrar(novedades(h, h("a.boton.claro", { href: "#" }, "Volver"))); return $(".version").classList.remove("nueva"); }
  const id = Number(new URLSearchParams(location.hash.slice(1)).get("locke"));
  try { await (id ? pantallaLocke(id) : pantallaLockes()); }
  catch (e) { if (yo) mostrar(h("p.panel.error", {}, e.message)); }
}
addEventListener("hashchange", pintar);
T = await (await fetch("/tablas.json")).json();
yo = await api("/yo").catch(() => null);
pintar();

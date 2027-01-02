// Para jugar desde el navegador en el móvil o en el ordenador. Todo el texto que viene de fuera se pinta con nodos de texto, nunca como HTML.
import { borrar, borrarRom, leer, poner } from "./almacen.js";
import { entregar } from "./copia.js";
import { ajustes, cargarBotones, colocarBotones, guardar as guardarAjustes, panelBotones, resumenTeclado } from "./botones.js";
import { Juego } from "./juego.js";
import { medir } from "./medir.js";
import { pedir, Rechazado } from "./red.js";
import { h, sprite, vistaLocke } from "/locke.js";
import { charla } from "/charla.js";
import { cabecera, volverALista } from "/marco.js";
import { novedades, version } from "/novedades.js";

const vista = document.querySelector("#vista"), SAV = 524288;
let sesion = null, T = null, mirando = null, partida = null, turno = 0;

const mostrar = (...x) => { mirando?.cerrar(); mirando = null; document.body.classList.remove("jugando", "entrada"); cabecera(h, sesion?.nombre, cerrarSesion); vista.replaceChildren(...x.flat().filter(Boolean)); scrollTo(0, 0); };
const columna = (...x) => h("div.columna", {}, x);
const instalada = () => navigator.standalone || matchMedia("(display-mode: standalone)").matches;
const esIPhone = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
const raton = () => matchMedia("(hover: hover) and (pointer: fine)").matches;
/** Quien viene de la web vuelve a la web, que enseña lo mismo y no se sale de su pestaña. */
const deLaWeb = () => { try { return !instalada() && sessionStorage.getItem("web"); } catch { return null; } };
const alLocke = id => deLaWeb() ? location.replace("/#locke=" + id) : location.reload();

// --- instalar ---
function pantallaInstalar() {
  mostrar(columna(h("section.panel", {}, h("h1", {}, "Ponla en tu pantalla de inicio"),
    h("p", {}, "Así se abre a pantalla completa y el iPhone no te borra la partida."),
    h("ol.pasos", {}, h("li", {}, "Abre esta página en Safari."), h("li", {}, "Toca Compartir. En los iOS nuevos está dentro del botón ···"), h("li", {}, "Elige «Añadir a pantalla de inicio»."), h("li", {}, "Abre Sincrolocke desde su icono y entra con tu cuenta.")),
    h("button.liso", { onclick: inicio }, "Seguir sin instalarla"), h("small", {}, "Si empiezas aquí y la instalas después, la partida no se pasa sola."))));
}

// --- entrar ---
function pantallaEntrar(motivo) {
  const err = h("p.error", { role: "alert" }, motivo || ""), b = h("button.principal", { type: "submit" }, "Entrar");
  const campo = (texto, props) => h("label", {}, texto, h("input", { required: true, ...props }));
  mostrar(h("div.estrecho", {}, h("div.lema", {}, h("img", { src: "/icono.svg", alt: "" }), h("b", {}, "Sincrolocke"), h("p", {}, "El locke con tus amigos, en tiempo real y sin trampas.")), h("form.panel", { onsubmit: async ev => {
    ev.preventDefault(); err.textContent = ""; b.disabled = true;
    const f = new FormData(ev.target);
    try {
      const d = await pedir("/cliente/entrar", { datos: { usuario: f.get("usuario").trim(), clave: f.get("clave") } });
      sesion = { token: d.token, nombre: d.nombre };
      await poner("sesion", sesion);
      return pintar();
    } catch (x) { err.textContent = x.message; }
    b.disabled = false;
  } }, h("h1", {}, "Entra con tu cuenta"), h("p.suave", {}, "La misma que usas en la web del grupo."),
    campo("Usuario", { name: "usuario", autocomplete: "username", autocapitalize: "none", spellcheck: false, maxLength: 20 }),
    campo("Contraseña", { type: "password", name: "clave", autocomplete: "current-password", maxLength: 200 }), err, b),
    h("p.panel.otra", {}, "¿Aún no tienes cuenta?", h("a.boton.claro", { href: "/#invitacion" }, "Créala en la web")), version && h("small.pie", {}, `v${version}`)));
  document.body.classList.add("entrada");
}

/** Con la sesión de la web basta: no hay que escribir la contraseña otra vez. */
async function pase() {
  try {
    const r = await fetch("/api/cliente/pase", { method: "POST", headers: { "X-Sincrolocke": "1" } });
    if (!r.ok) return false;
    const d = await r.json(); sesion = { token: d.token, nombre: d.nombre }; await poner("sesion", sesion);
    return true;
  } catch { return false; }
}
async function cerrarSesion() {
  await fetch("/api/salir", { method: "POST", headers: { "X-Sincrolocke": "1" } }).catch(() => {});       // y la de la web en este navegador
  await borrar("sesion"); sesion = null; history.replaceState(null, "", "/jugar/"); pantallaEntrar();
}

// --- lockes ---
/** Qué se ve lo dice la dirección: #locke=1, #partida=1 (controles y copias), #jugar=1, #novedades o la lista. */
async function pintar(primera) {
  const mio = ++turno;
  if (partida) { const j = partida; partida = null; await j.salir().catch(() => {}); return location.reload(); }       // ha pulsado Atrás jugando
  if (!sesion) return pantallaEntrar();
  if (location.hash === "#novedades") { mostrar(novedades(h, h("a.boton.claro", { href: "#" }, "Volver"))); return document.querySelector(".version")?.classList.remove("nueva"); }
  const p = new URLSearchParams(location.hash.slice(1)), id = +(p.get("jugar") || p.get("partida") || p.get("locke"));
  if (!vista.children.length) mostrar(h("p.suave", {}, "Cargando…"));
  let l, pub;
  try { [l, pub] = await Promise.all(["/lockes", "/publicos"].map(r => pedir(r, { token: sesion.token }))); }
  catch (e) {
    if (mio !== turno) return;
    if (e instanceof Rechazado && e.codigo === 401) { await borrar("sesion"); sesion = null; return await pase() ? pintar() : pantallaEntrar("Tu sesión ha caducado o la has abierto en más de cinco dispositivos."); }
    return mostrar(columna(h("section.panel", {}, h("h1", {}, "No llego al servidor"), h("p", {}, e.message), h("button.principal", { onclick: () => pintar() }, "Probar otra vez"))));
  }
  if (mio !== turno) return;
  if (!id && primera && l.length === 1 && !pub.length) { history.replaceState(null, "", "#locke=" + l[0].id); return pantallaLocke(l[0]); }       // con uno solo, directo a él
  if (!id) return pantallaLockes(l, pub);
  const x = l.find(y => y.id === id);
  if (!x) return mostrar(columna(h("section.panel", {}, h("p", {}, "No juegas en ese locke."), volverALista(h))));
  if (p.has("partida")) return pantallaPartida(x);
  if (p.has("jugar") && await lista(x)) { history.replaceState(null, "", "#locke=" + id); return jugar(x, claveDe(x)); }       // al recargar, al locke
  if (p.has("jugar")) { history.replaceState(null, "", "#partida=" + id); return pantallaPartida(x); }
  if (deLaWeb()) return location.replace("/#locke=" + id);
  return pantallaLocke(x);
}
const claveDe = l => `${sesion.nombre}/${l.id}`, lista = async l => !!l.final_sha && (await leer("rom/" + claveDe(l)))?.sha === l.final_sha;

const pantallaLockes = (l, pub) => mostrar(h("h1", {}, "Lockes"),
  l.length > 0 && h("ul.lockes", {}, l.map(x => h("li", {}, h("a", { href: "#locke=" + x.id }, h("b", {}, x.nombre), h("span", {}, x.jugadores === 1 ? "1 jugador" : `${x.jugadores} jugadores`))))),
  pub.map(invitacion),
  !l.length && !pub.length && h("section.panel", {}, h("p", {}, `Aún no estás en ningún locke. Dile al administrador que tu usuario es «${sesion.nombre}».`), h("button", { onclick: () => pintar() }, "Volver a mirar")));

async function pantallaLocke(l) {
  const mio = turno, ya = await lista(l);
  try {
    const v = await verLocke(l.id, { volver: () => volverALista(h), botones: () => [
      h("button.principal.jugar", { onclick: () => ya ? jugar(l, claveDe(l)) : location.hash = "partida=" + l.id }, "▶\uFE0E Jugar"), h("a.boton.claro", { href: "#partida=" + l.id }, "Controles y copias")] },
      n => poner("chat/" + claveDe(l), n).catch(() => {}));
    if (mio !== turno) return v.cerrar();
    mostrar(v.nodo); mirando = v;
  } catch (e) { if (mio === turno) mostrar(columna(h("section.panel", {}, h("p.error", {}, e.message), h("button", { onclick: () => pintar() }, "Probar otra vez"), volverALista(h)))); }
}
/** Lo de cada uno para jugar: su ROM, los controles y las copias. */
const pantallaPartida = async l => { const mio = turno, t = await tarjeta(l); if (mio === turno) mostrar(columna(h("a.volver", { href: deLaWeb() ? "/#locke=" + l.id : "#locke=" + l.id }, `← Volver a ${l.nombre}`), t)); };

function invitacion(p) {
  const err = h("p.error", { role: "alert" }), b = h("button.principal", { disabled: p.plazas === 0, onclick: async () => {
    err.textContent = ""; b.disabled = true;
    try { await pedir(`/lockes/${p.id}/unirse`, { token: sesion.token, datos: {} }); location.hash = "locke=" + p.id; }
    catch (e) { err.textContent = e.message; b.disabled = false; }
  } }, "Sí, entrar");
  return h("section.panel", {}, h("h2", {}, `¿Quieres entrar en ${p.nombre}?`), p.plazas === 0 && h("p.suave", {}, "No quedan plazas."), err, b);
}

/** Todo lo del locke: los demás jugadores, rutas, niveles, cajas, historial y chat. `props`: los botones y el enlace de salida. */
async function verLocke(id, props, alLeer) {
  T ??= await (await fetch("/tablas.json")).json();
  const v = vistaLocke({ id, T, alLeer, cada: 8000, cabeceras: () => ({ Authorization: "Bearer " + sesion.token }), ...props, api: (ruta, datos) => pedir(ruta, { token: sesion.token, datos }) });
  try { await v.cargar(); } catch (e) { v.cerrar(); throw e; }
  return v;
}
async function tarjeta(l) {
  const clave = `${sesion.nombre}/${l.id}`, [ficha, sav] = await Promise.all(["rom/", "sav/"].map(k => leer(k + clave)));
  const estado = h("p.suave", { role: "status" }), titulo = h("h2", {}, l.nombre);
  if (!l.final_sha) return h("section.panel.partida", {}, titulo, h("p.suave", {}, "Todavía no hay ROM para ti. Avisa al administrador."), estado);
  const nueva = ficha && (l.antes || "").split(",").includes(ficha.sha);
  if (ficha?.sha !== l.final_sha) {
    const fichero = h("input", { type: "file", hidden: true, onchange: () => fichero.files[0] && preparar(l, clave, fichero.files[0], estado, boton) });
    const boton = h("button.principal", { onclick: () => fichero.click() }, "Elegir mi HeartGold");
    return h("section.panel.partida", {}, titulo, nueva && h("p.nota", {}, "Hay una versión nueva de tu ROM. Elige otra vez tu HeartGold: tu partida sigue donde la dejaste."), h("p", {}, "Elige tu HeartGold original (el .nds). No sale de este dispositivo: aquí se le aplican los cambios de tu locke."), boton, fichero, estado);
  }
  const importar = h("input", { type: "file", hidden: true, onchange: () => importar.files[0] && recuperar(clave, importar.files[0], !!sav, estado) }), previa = await leer("previa/" + clave);
  return h("section.panel.partida", {}, titulo,
    h("button.principal.grande", { onclick: () => jugar(l, clave) }, "Jugar"),
    h("p.suave", {}, "Sigues por donde ibas, también si jugaste en otro dispositivo. Se guarda sola cada minuto. Los de tu locke pueden ver tu pantalla en directo mientras juegas."),
    raton() && h("p.suave", {}, "Teclado: ", resumenTeclado(), " La pantalla de abajo va con el ratón. También vale un mando."),
    h("button", { onclick: () => mostrar(columna(panelBotones(h, { cerrar: () => pintar() }))) }, "Configurar botones"),
    h("details", {}, h("summary", {}, "Copias de seguridad"),
      h("p.suave", {}, "No hacen falta para jugar: la partida se pasa sola de un dispositivo a otro. Si quieres traer una de fuera, es un archivo .sav."),
      previa && h("button", { onclick: () => volverAPrevia(clave) }, `Volver a la partida anterior (${cuanto(previa)})`),
      h("div.fila", {}, h("button", { disabled: !sav, onclick: async () => { estado.textContent = await exportar(l.nombre, sav); } }, "Guardar una copia"),
        h("button", { onclick: () => importar.click() }, "Traer un .sav"))), importar, estado);
}

const cuanto = x => x ? [x.momento || x.t ? new Date(x.t || x.momento * 1000).toLocaleString("es-ES", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "", x.tiempo >= 0 ? horas(x.tiempo) + " de juego" : ""].filter(Boolean).join(", ") : "partida nueva";
const horas = s => `${Math.floor(s / 3600)} h ${Math.floor(s / 60) % 60} min`;

/** Cambia la partida actual por la que se apartó al elegir sola la buena. La actual pasa a ser la anterior. */
async function volverAPrevia(clave) {
  const [p, sav, punto, sync] = await Promise.all(["previa/", "sav/", "punto/", "sync/"].map(k => leer(k + clave)));
  await (p.sav ? poner("sav/" + clave, p.sav) : borrar("sav/" + clave));
  await (p.punto ? poner("punto/" + clave, p.punto) : borrar("punto/" + clave));
  await poner("previa/" + clave, { sav, punto, t: sync?.t, tiempo: sync?.tiempo });
  await poner("sync/" + clave, { base: 0, ...sync, sucio: true, elegida: true, t: Date.now(), tiempo: p.tiempo });
  await pintar();
}

function preparar(l, clave, fichero, estado, boton) {
  boton.disabled = true;
  navigator.storage?.persist?.().catch(() => {});
  const w = new Worker(new URL("./preparar.js", import.meta.url), { type: "module" });
  const fin = m => { w.terminate(); boton.disabled = false; estado.className = "error"; estado.textContent = m; };
  estado.className = "suave"; estado.textContent = "Comprobando tu HeartGold…";
  w.onmessage = ({ data }) => { if (data.ok) { w.terminate(); pintar(); } else if (data.error) fin(data.error); else estado.textContent = data.texto; };
  w.onerror = () => fin("No se ha podido preparar la ROM. Cierra otras apps y prueba otra vez.");
  w.postMessage({ fichero, clave, token: sesion.token, locke: { id: l.id, base_sha: l.base_sha, parche_sha: l.parche_sha, final_sha: l.final_sha, final_tam: l.final_tam } });
}

// --- copias de la partida ---
const exportar = (nombre, datos) => entregar(new File([datos], `${nombre.replace(/[^\p{L}\p{N} _-]/gu, "")} ${new Date().toISOString().slice(0, 10)}.sav`, { type: "application/octet-stream" }), { movil: !raton(), bajar: f => {
  const a = h("a", { href: URL.createObjectURL(f), download: f.name });
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
} });

async function recuperar(clave, fichero, habia, estado) {
  // Vale un .sav de 512 KB y el .dsv de DeSmuME, que es lo mismo con una coletilla
  if (fichero.size !== SAV && fichero.size !== SAV + 122) { estado.className = "error"; estado.textContent = "Eso no es una partida de HeartGold (.sav de 512 KB)."; return; }
  const poner_ = async () => {
    await poner("sav/" + clave, await fichero.slice(0, SAV).arrayBuffer());
    await borrar("punto/" + clave);
    await poner("sync/" + clave, { base: 0, ...await leer("sync/" + clave), sucio: true, elegida: true, t: Date.now(), tiempo: undefined });
    await pintar();
  };
  if (!habia) return poner_();
  estado.className = ""; estado.replaceChildren("La partida que tienes ahora se perderá. ", h("button", { onclick: poner_ }, "Cambiarla por la copia"));
}

// --- jugar ---
function jugar(l, clave) {
  mirando?.cerrar(); mirando = null;
  const pantallas = ["Pantalla de arriba", "Pantalla táctil"].map(t => h("canvas", { width: 256, height: 192, "aria-label": t }));
  const tecla = (n, c) => h("div.tecla." + c, { "data-tecla": n }, n), punto = h("span.punto"), ojo = h("span.ojo"), globo = h("span.nuevos", { hidden: true }), aviso = h("p.burbuja", { role: "status", hidden: true });
  const menu = h("button.menu", { "aria-label": "Menú", onclick: () => pausa("Pausa") }, "☰", h("span.rotulo", {}, "Menú"), punto, ojo, globo);
  // Con el dedo, al tocar: con otro dedo en la cruceta el navegador no manda el clic
  let tocado = false;
  const rapido = h("button.rapido", { "aria-label": "Acelerar", onpointerdown: ev => { tocado = ev.pointerType !== "mouse"; if (tocado) j.acelerar(); },
    onclick: ev => { if (tocado && ev.detail) tocado = false; else j.acelerar(); rapido.blur(); } }, "×1");
  const barras = [];
  /** La barra de volumen. Hay una en el menú y, si caben, otra junto a él: van a la par. */
  const volumen = i => {
    const dibujo = h("span", { "aria-hidden": "true" }), b = h("input", { type: "range", min: 0, max: 100, step: 5, "aria-label": "Volumen",
      oninput: () => { ajustes.volumen = +b.value; j.volumen(); barras.forEach(x => x()); }, onchange: () => { guardarAjustes().catch(() => {}); b.blur(); } });       // sin el foco: las flechas son para el juego
    const pon = () => { b.value = ajustes.volumen; dibujo.textContent = ajustes.volumen ? "🔊" : "🔇"; };
    barras[i] = pon; pon();
    return h("label.volumen", {}, dibujo, b);
  };
  const zona = h("div.mandos", {}, tecla("L", "l"), h("div.medio", {}, menu, rapido, volumen(0), h("button.fin", { onclick: () => j.listo && dejar() }, "Guardar y salir")), tecla("R", "r"),
    h("div.cruceta", {}, ["arr", "izq", "der", "aba"].map(d => h("span." + d, { "data-dir": d }))),
    h("div.centro", {}, tecla("Select", "select"), tecla("Start", "start")),
    h("div.rombo", {}, tecla("X", "x"), tecla("Y", "y"), tecla("A", "a"), tecla("B", "b")));
  const capa = h("div.capa", {}, h("section.panel", {}, h("h2", {}, l.nombre), h("p", { role: "status" }, "Abriendo…")));
  let texto = "Aún no se ha enviado nada.", reloj = 0;
  const teVen = h("p.ven", {}, "Ahora no te ve nadie en directo."), botonLocke = h("button", { onclick: ev => ver(ev) }, "Ver el locke");
  const alChat = n => { globo.hidden = !n; globo.textContent = `💬 ${n > 99 ? "99+" : n}`; };
  const alMirar = l => { ojo.textContent = l.length ? `👁${l.length}` : ""; teVen.classList.toggle("hay", l.length > 0); teVen.replaceChildren(...(l.length ? ["👁 Te ven en directo: ", h("b", {}, l.join(", "))] : ["Ahora no te ve nadie en directo."])); };
  const avisa = (tipo, t) => {
    if (tipo === "roto") return void capa.replaceChildren(h("section.panel", {}, h("h2", {}, "Algo ha fallado"), h("p", {}, t), h("button.principal", { onclick: volver }, "Volver"))), capa.hidden = false;
    punto.className = "punto " + tipo;
    if (tipo !== "bien" && t !== texto) { aviso.textContent = t; aviso.hidden = false; clearTimeout(reloj); reloj = setTimeout(() => aviso.hidden = true, 8000); }
    else if (tipo === "bien") aviso.hidden = true;
    texto = t;
  };
  /** Lo que no se le puede pasar al jugador: sale encima del juego, sin pararlo. */
  const nota = h("div.recuerdo", { role: "status", hidden: true, onclick: ev => quita(ev) });
  let relojNota = 0, visible = null;
  const esperan = [];                                  // regalos y menciones: si otro aviso los tapa o el juego está en pausa, salen después
  const quita = ev => {
    if (!ev && visible && !capa.hidden && esperan.includes(visible)) return void (relojNota = setTimeout(quita, 500));       // con el menú abierto no lo ve
    nota.hidden = true; if (visible && esperan[0] === visible) esperan.shift(); visible = null; sigue();
  };
  const sigue = () => { clearTimeout(relojNota); if (esperan.length) capa.hidden ? ensena(esperan[0]) : relojNota = setTimeout(sigue, 500); };
  const TEXTO = {
    ruta: d => [d.repetido ? "ball" : d.hierba ? "ball" : "🎣", T.lugares[d.lugar], d.repetido ? "Pokémon repetido, puedes elegir el siguiente" : d.hierba ? "Área nueva, Pokémon no capturado" : "Área nueva, solo se puede pescar"],
    primero: d => [sprite(d.especie), `${T.especies[d.especie]} es el que cuenta`, `Es el primero de ${T.lugares[d.lugar]}.`],
    repetido: d => [sprite(d.especie), `${T.especies[d.especie]} está repetido`, `Ya tenías a ${T.especies[d.tenia]}. Puedes saltártelo: contará el siguiente de ${T.lugares[d.lugar]}.`],
    evento: d => [sprite(d.especie), `${T.especies[d.especie]} es de evento`, `Puedes capturarlo: es legal y no gasta el de ${T.lugares[d.lugar]}.`],
    devuelto: d => ["🌳", d.estaba ? "El evento de la Ruta 36 sigue en su sitio" : "El evento de la Ruta 36 ha vuelto", d.estaba ? "Aún no lo habías gastado. Ve a por él." : "Tienes otra oportunidad de capturarlo."],
    regalo: d => ["🎁", "Tienes un regalo en la mochila", d.objetos.map(({ objeto: o, cuantos }) => o === 50 ? `${cuantos} Carameloraros: 10 por cada medalla.` : o === 216 ? "El Repartir Exp." : `La MT${String(o - 327).padStart(2, "0")}, que te enseña Destello.`).join(" ")],
    movidos: d => ["🎁", d.cuantos === 1 ? "Tu Carameloraro ya está en Medicinas" : `Tus ${d.cuantos} Carameloraros ya están en Medicinas`, "Estaban en el bolsillo de Objetos por error."],
    mencion: d => ["💬", `${d.nombre} en el chat`, d.texto],
  };
  const ensena = x => {
    const [icono, titulo, texto] = TEXTO[x.tipo](x.d);
    visible = x;
    nota.className = "recuerdo " + x.tipo; nota.replaceChildren(h("span.icono", { "aria-hidden": "true" }, icono === "ball" ? h("i.ball", {}) : icono), h("b", {}, titulo), h("span", {}, texto)); nota.hidden = false;
    clearTimeout(relojNota); relojNota = setTimeout(quita, Math.min(9000 + 60 * Math.max(0, texto.length - 80), 20000));
  };
  const recuerda = (tipo, d) => {
    if (!T) return;
    const x = { tipo, d };
    if (tipo === "ruta" || tipo === "primero" || tipo === "repetido" || tipo === "evento") return ensena(x);
    esperan.push(x);
    if (!visible) sigue();
  };
  /** Ha abierto el chat: las menciones ya las ha leído. */
  const leidas = () => { esperan.splice(0, esperan.length, ...esperan.filter(x => x.tipo !== "mencion")); if (visible?.tipo === "mencion") quita(true); };
  /** El chat del menú. Es siempre el mismo: lo que se deja a medias de escribir sigue ahí al volver a abrirlo. */
  const chat = charla({ h, manda: async d => { await pedir(`/lockes/${l.id}/chat`, { token: sesion.token, datos: d }); await traeChat(); }, alLeer: n => { if (n > (j.envio.leido || 0) || !globo.hidden) j.envio.lee(n); leidas(); } });
  let chatA = -Infinity;
  const traeChat = async () => { chatA = performance.now(); const d = await pedir(`/lockes/${l.id}/chat`, { token: sesion.token }); if (chatVisible()) chat.pintar(d); };
  const chatVisible = () => chat.nodo.isConnected && !capa.hidden && !document.hidden;
  const repasaChat = () => { if (chatVisible() && performance.now() - chatA > 4000) traeChat().catch(e => chat.vacio() && chat.falla(e.message)); };
  setInterval(repasaChat, 1000);                       // al salir del juego se recarga la página
  const volver = () => { partida = null; alLocke(l.id); };
  const dejar = async () => { j.parar(); capa.replaceChildren(h("section.panel", {}, h("p", { role: "status" }, "Guardando y enviando…"))); capa.hidden = false; await j.salir(); volver(); };
  const pausa = titulo => {
    j.parar();
    const nota = h("p.suave", { role: "status" }, texto);
    capa.replaceChildren(h("div.parada", {}, h("section.panel.sigue", {}, h("h2", {}, titulo), teVen,
      h("button.principal.grande", { onclick: () => { capa.hidden = true; j.seguir(); } }, "Seguir jugando")), chat.nodo, h("section.panel.opciones", {},
      botonLocke,
      volumen(1),
      !raton() && h("label.casilla", {}, h("input", { type: "checkbox", checked: ajustes.ocultos, onchange: ev => { ajustes.ocultos = ev.target.checked; despeja(); guardarAjustes().catch(() => {}); } }), "Juego con mando: ocultar los botones de la pantalla"),
      h("button", { onclick: botones }, "Configurar botones"),
      h("small", {}, "El juego se guarda solo cada minuto."),
      h("button", { onclick: dejar }, "Guardar y salir"),
      nota, h("small", {}, j.rinde()), prueba())));
    capa.hidden = false; capa.scrollTop = 0;
    chat.alFinal(); chatA = -Infinity; repasaChat();
  };
  /** «No me acelera»: unos números para saber si es el procesador, el navegador o la app. */
  const prueba = () => {
    const sale = h("p.medida", { role: "status", hidden: true }), copiar = h("button", { hidden: true, onclick: async () => { try { await navigator.clipboard.writeText(sale.textContent); copiar.textContent = "Copiado"; } catch { copiar.textContent = "Haz una captura de pantalla"; } } }, "Copiar");
    return h("details", {}, h("summary", {}, "¿No te acelera bien?"), h("p.suave", {}, "Juega un poco en ×3, vuelve aquí y mide. Tarda 5 segundos."),
      h("button", { onclick: async ev => {
        ev.target.disabled = true; copiar.hidden = true; sale.hidden = false; sale.textContent = "Midiendo…";
        await new Promise(si => setTimeout(si, 60));
        try { sale.textContent = await medir(j); copiar.hidden = false; copiar.textContent = "Copiar"; } catch (e) { sale.textContent = "No se ha podido medir: " + e.message; }
        ev.target.disabled = false;
      } }, "Medir velocidad"), sale, copiar);
  };
  const ver = async ev => {                           // el juego sigue abierto y en pausa debajo
    ev.target.disabled = true;
    try {
      const v = await verLocke(l.id, { botones: () => [h("button.principal", { onclick: () => { v.cerrar(); pausa("Pausa"); } }, "Volver al juego")] }, n => { j.envio.lee(n); leidas(); });
      ev.target.disabled = false;
      capa.replaceChildren(h("div.mirador", {}, v.nodo)); capa.scrollTop = 0;
    } catch (e) { ev.target.disabled = false; capa.querySelector(".opciones [role=status]:not([hidden])").textContent = e.message; }
  };
  const botones = () => {
    const vuelve = () => { j.mandos.configurar(); capa.hidden = false; pausa("Pausa"); };
    capa.replaceChildren(panelBotones(h, { cerrar: vuelve, colocar: getComputedStyle(zona.querySelector(".cruceta")).display !== "none" && (() => { capa.hidden = true; capa.parentNode.append(colocarBotones(h, zona, vuelve)); }) }));
  };
  const corta = () => { capa.replaceChildren(h("section.panel", {}, h("h2", {}, "Partida abierta en otro sitio"), h("p", {}, "La has abierto en otro dispositivo o pestaña, así que aquí se ha parado."), h("button.principal", { onclick: volver }, "Volver"))); capa.hidden = false; };
  // Tiene que nacer dentro de la pulsación para que el iPhone deje sonar
  const j = new Juego({ locke: l, clave, token: sesion.token, lienzos: pantallas, zona, avisa, para: () => pausa("En pausa"), corta, alAcelerar: n => { rapido.textContent = "×" + n; rapido.classList.toggle("activo", n > 1); }, alMirar, alChat, alMencion: m => recuerda("mencion", m), recuerda });
  const consola = h("div.consola", {}, h("div.pantallas", {}, pantallas, nota), aviso, zona, capa);
  const despeja = () => { consola.classList.toggle("despejada", ajustes.ocultos); j.mandos.configurar(); };
  vista.replaceChildren(consola);
  document.body.classList.add("jugando");
  despeja();                                           // ahora que ya están en la página se pueden colocar
  const abrir = async () => {
    const e = capa.querySelector("p");
    fetch("/tablas.json").then(r => r.json()).then(t => T ??= t, () => {});
    try { await j.abrir(t => e.textContent = t); capa.hidden = document.hidden ? false : true; if (document.hidden) j.apartar(); }
    catch (x) {
      console.error(x);
      if (x.message === "falta la ROM") await borrarRom(clave);
      avisa("roto", x.message === "falta la ROM" ? "El dispositivo ha borrado la ROM. Vuelve a elegir tu HeartGold: tu partida sigue guardada." : `No se ha podido abrir el juego: ${x.message}`);
    }
  };
  partida = j;
  if (navigator.locks) navigator.locks.request("juego", { ifAvailable: true }, c => c ? abrir().then(() => new Promise(() => {})) : avisa("roto", "Ya estás jugando en otra pestaña. Ciérrala primero."));
  else abrir();
}

async function inicio() {
  try { await cargarBotones(); sesion = await leer("sesion"); } catch (e) { return mostrar(columna(h("section.panel", {}, h("p.error", {}, e.message)))); }
  const web = deLaWeb();
  if (!sesion || (web && web !== sesion.nombre)) { mostrar(h("p.suave", {}, "Cargando…")); await pase(); }
  addEventListener("hashchange", () => pintar());
  pintar(true);
}
// Safari hace zoom con dos dedos o dos toques: mientras se juega, no
for (const t of ["touchstart", "touchmove", "gesturestart", "dblclick"])
  document.addEventListener(t, e => { if (document.body.classList.contains("jugando") && !e.target.closest?.("button,input,.capa")) e.preventDefault(); }, { passive: false });
esIPhone() && !instalada() ? pantallaInstalar() : inicio();

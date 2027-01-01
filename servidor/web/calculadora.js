// La pestaña «Calculadora»: cuánto se quitan dos Pokémon, sean de quien sean o puestos a mano. Las cuentas están en calcula.js.
import { TIPOS, debilidades, estadisticas, golpe, rapidez, tiposDe } from "./calcula.js";
import { guardados, rival } from "./torneo.js";

const A_MANO = "mano", EST = ["PS", "Ataque", "Defensa", "Velocidad", "At. Esp.", "Def. Esp."], CORTO = ["PS", "At.", "Def.", "Vel.", "At. E.", "Def. E."];
const ESTADOS = [["", "Ninguno"], ["quemado", "Quemado"], ["envenenado", "Envenenado"], ["paralizado", "Paralizado"], ["dormido", "Dormido"], ["congelado", "Congelado"]];
const CLIMAS = [["", "Normal"], ["sol", "Sol"], ["lluvia", "Lluvia"], ["arena", "Tormenta de arena"], ["granizo", "Granizo"]];
const EFICACIA = { 4: "Supereficaz (×4)", 2: "Muy eficaz (×2)", .5: "Poco eficaz (×½)", .25: "Muy poco eficaz (×¼)" };
const VECES = { .5: "½", .25: "¼", .125: "⅛" };
const plano = x => x.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim(), entre = (x, a, b, si) => Number.isFinite(x = parseInt(x, 10)) ? Math.min(b, Math.max(a, x)) : si;
const pct = x => x >= .9995 ? 100 : Math.max(1, Math.min(99, Math.round(x * 100)));

/** `P`: { h, T, sprite, datos(), saber(u), cajas(u), vivo(u, m), nombre(m) }. El nodo se hace una vez y se pone al día con `actualiza()`: así no se pierde lo que se estaba escribiendo. */
export function calculadora(P) {
  const { h, T } = P, op = (l, x) => l.map(([v, t]) => h("option", { value: v, selected: v === x }, t));
  let G = null, ataques = new Map(), reglas = "juego", clima = "", critico = false;
  const indices = Object.fromEntries(["especies", "movimientos", "objetos"].map(k => [k, new Map(T[k].map((x, i) => [plano(x), i]).filter(([, i]) => i).reverse())]));
  const listas = Object.keys(indices).map(k => h("datalist", { id: "calc-" + k }, T[k].slice(1).map(x => h("option", { value: x }))));
  const conLista = (k, texto, ayuda, pon) => { const e = h("input", { placeholder: ayuda, "aria-label": ayuda, autocomplete: "off", value: texto, oninput: e => { const i = indices[k].get(plano(e.target.value)); if (i || !e.target.value.trim()) pon(i || 0); }, onfocus: e => e.target.select() }); e.setAttribute("list", "calc-" + k); return e; };
  const gen = () => P.datos().jugadores.find(j => j.id === P.datos().yo)?.gen ?? P.datos().jugadores.find(j => j.gen !== null)?.gen ?? 4;
  const genDe = l => P.datos().jugadores.find(j => j.id === l.u)?.gen ?? gen(), manda = () => reglas === "juego" ? 4 : gen() || 9;

  /** `l.t`: no es su equipo de ahora, sino el que se guardó al apuntarse al torneo en marcha. */
  function lado(turno) {
    const l = { u: null, t: false, m: null, nivel: null, ps: null, estado: "", sube: [0, 0, 0, 0, 0, 0], reflejo: false, pantalla: false, cajas: [], mano: null };
    const deQuien = h("select", { "aria-label": "De quién", onchange: () => { const x = deQuien.value; x === A_MANO ? l.elige(A_MANO) : l.elige(+x.replace("t", ""), x[0] === "t"); } });
    const cual = h("select", { "aria-label": "Pokémon", onchange: () => pon(suyos().find(m => m.uid === cual.value)) });
    const cuerpo = h("div.caja", {}), numeros = h("div.numeros"), flojo = h("div.flojo"), chapas = h("div.chapas");
    const clave = () => l.t ? "t" + l.u : String(l.u), guardado = () => guardados(P.datos()).find(j => j.id === l.u)?.equipo;
    // Los del torneo juegan como se guardaron, aunque hayan muerto después
    const equipo = () => (l.t ? guardado() : P.datos().jugadores.find(j => j.id === l.u)?.estado?.equipo) || [], suyos = () => [...equipo(), ...l.cajas], vale = m => !m.huevo && (l.t || P.vivo(l.u, m));
    let firma = "";
    const opciones = ya => {
      const g = (t, x) => x.length > 0 && h("optgroup", { label: t }, x.map(m => h("option", { value: m.uid, selected: m.uid === l.m?.uid }, P.nombre(m)))), a = equipo().filter(vale), b = l.cajas.filter(vale), f = [...a, ...b].map(m => m.uid + P.nombre(m)).join();
      if (f === firma && !ya) return;
      firma = f;
      cual.replaceChildren(...[g(l.t ? "Equipo del torneo" : "Equipo", a), g("En el PC", b), !a.length && !b.length && h("option", { value: "" }, "No tiene ninguno")].filter(Boolean));
    };
    l.elige = (u, t = false) => { l.u = u; l.t = t; deQuien.value = clave(); if (t) { reglas = "showdown"; pintaModo(); } elegirDe(); };        // los torneos se juegan en Showdown
    function elegirDe(uid) {
      firma = ""; l.cajas = []; l.m = null;
      cual.hidden = l.u === A_MANO;
      if (l.u === A_MANO) return pon(l.mano ??= { especie: 0, forma: 0, nivel: lados[1 - turno]?.nivel ?? lados[1 - turno]?.m?.nivel ?? 50, naturaleza: 0, habilidad: 0, objeto: 0, movs: [0, 0, 0, 0], ivs: Array(6).fill(15), evs: Array(6).fill(0), genero: 2, amistad: 255 });
      const u = l.u, e = equipo().filter(vale);
      pon(e.find(m => m.uid === uid) || e[turno && e.length > 1 && lados[0]?.u === u && lados[0].t === l.t ? 1 : 0]); opciones(true);
      if (!l.t) P.cajas(u).then(c => { if (l.u !== u || l.t) return; l.cajas = c; opciones(); if (!l.m) pon(c.find(vale)); }, () => {});
    }
    /** Cambia de Pokémon: se rehacen sus campos y se quitan los apaños del anterior. */
    function pon(m) {
      Object.assign(l, { m: m || null, nivel: null, ps: null, estado: "", sube: [0, 0, 0, 0, 0, 0] });
      campos(); calcular();
    }
    /** El mismo Pokémon con otros datos, sin rehacer los campos: se queda lo que se haya escrito. */
    function alDia(m) {
      const igual = JSON.stringify(m) === JSON.stringify(l.m);
      l.m = m;
      if (igual) return;
      const n = cuerpo.querySelector("input[type=number]");
      if (l.nivel === null && n && n !== document.activeElement) n.value = m.nivel;
      retrato();
    }
    const num = (t, value, min, max, pon) => h("label", {}, t, h("input", { type: "number", inputMode: "numeric", min, max, value, oninput: e => { pon(entre(e.target.value, min, max, null)); calcular(); } }));
    const cara = h("div.cara");
    function campos() {
      const m = l.m;
      if (!m) return cuerpo.replaceChildren(h("p.suave", {}, "Elige un Pokémon."));
      const mano = l.u === A_MANO, cambia = (k, i) => x => { if (i === undefined) m[k] = x; else m[k][i] = x; if (k === "especie") retrato(); calcular(); };
      retrato();
      cuerpo.replaceChildren(...[mano && conLista("especies", T.especies[m.especie] && m.especie ? T.especies[m.especie] : "", "Escribe un Pokémon", cambia("especie")), cara,
        h("div.campos", {}, num("Nivel", l.nivel ?? m.nivel, 1, 100, x => { l.nivel = x; }), l.psCampo = num("PS que le quedan", "", 1, 999, x => { l.ps = x; })),
        mano && h("div.campos", {}, h("label", {}, "Naturaleza", h("select", { onchange: e => cambia("naturaleza")(+e.target.value) }, op(T.naturalezas.map((x, i) => [i, x]), m.naturaleza))),
          h("label", {}, "Habilidad", h("select", { onchange: e => cambia("habilidad")(+e.target.value) }, op([[0, "La que sea"], ...T.habilidades.map((x, i) => [i, x]).slice(1).sort((a, b) => a[1].localeCompare(b[1], "es"))], m.habilidad)))),
        mano && h("label", {}, "Objeto", conLista("objetos", m.objeto ? T.objetos[m.objeto] : "", "Ninguno", cambia("objeto"))),
        mano && h("div.campos.ataques", { role: "group", "aria-label": "Ataques" }, m.movs.map((x, i) => conLista("movimientos", x ? T.movimientos[x] : "", `Ataque ${i + 1}`, cambia("movs", i)))),
        mano && h("div.campos", {}, num("IV, en todo", m.ivs[0], 0, 31, x => m.ivs.fill(x ?? 15)), num("EV, en todo", m.evs[0], 0, 255, x => m.evs.fill(x ?? 0))),
        numeros, flojo,
        h("details", {}, h("summary", {}, "En mitad de un combate"), h("div.caja", {},
          h("label", {}, "Estado", h("select", { onchange: e => { l.estado = e.target.value; calcular(); } }, op(ESTADOS, l.estado))),
          h("div.campos.subidas", {}, [1, 2, 4, 5, 3].map(i => h("label", {}, EST[i], h("select", { onchange: e => { l.sube[i] = +e.target.value; calcular(); } }, op(Array.from({ length: 13 }, (_, n) => [6 - n, n === 6 ? "Igual" : n < 6 ? `+${6 - n}` : `−${n - 6}`]), l.sube[i]))))),
          h("div.fila", {}, [["reflejo", "Reflejo"], ["pantalla", "Pantalla Luz"]].map(([k, t]) => h("label.marca-si", {}, h("input", { type: "checkbox", checked: l[k], onchange: e => { l[k] = e.target.checked; calcular(); } }), t)))))].filter(Boolean));
    }
    const retrato = () => { const m = l.m; cara.replaceChildren(...(m.especie ? [P.sprite(m.especie, false, m.shiny), h("div", {}, h("b", {}, m.mote || T.especies[m.especie]), l.t && [" ", h("small", {}, "Como está en el torneo")], chapas)] : [])); };
    /** Con lo elegido, el Pokémon tal y como lo quiere calcula.js. */
    l.listo = r => {
      const m = l.m && { ...l.m, nivel: l.nivel ?? l.m.nivel };
      if (!m?.especie || !G) { numeros.replaceChildren(); flojo.replaceChildren(); return null; }
      const est = estadisticas(G, m, genDe(l)), ps = Math.min(l.ps ?? est[0], est[0]), tipos = tiposDe(T, m.especie, m.forma, r);
      l.psCampo.querySelector("input").placeholder = `Todos (${est[0]})`;
      chapas.replaceChildren(...[...new Set(tipos)].map(t => h("span.tipo.t" + t, {}, TIPOS[t])));
      numeros.replaceChildren(...est.map((x, i) => h("span", { title: EST[i] }, h("small", {}, CORTO[i]), h("b.num", {}, x))));
      const d = debilidades({ ...m, tipos }, r), sin = debilidades({ ...m, tipos, habilidad: 0 }, r), cuanto = new Map(sin);
      const linea = (t, vale) => { const x = d.filter(([, n]) => vale(n)); return x.length > 0 && h("p", {}, h("span", {}, t), x.map(([y, n]) => h("span.par", {}, h("span.tipo.t" + y, {}, TIPOS[y]), n > 0 && h("b.num", {}, "×" + (VECES[n] || n.toLocaleString("es-ES")))))); };
      flojo.replaceChildren(...[linea("Débil a", n => n > 1) || h("p", {}, h("span", {}, "Débil a"), "nada"), linea("Resiste", n => n > 0 && n < 1), linea("Inmune a", n => !n), d.some(([y, n]) => cuanto.get(y) !== n) && h("small", {}, `Contando su habilidad, ${T.habilidades[m.habilidad]}.`)].filter(Boolean));
      return { ...m, est, ps, tipos, amistad: m.amistad ?? 70, estado: l.estado, sube: l.sube, peso: G.pesos[m.especie], reflejo: l.reflejo, pantalla: l.pantalla };
    };
    l.actualiza = () => {
      const quienes = P.datos().jugadores.filter(j => j.estado), van = guardados(P.datos()), f = [...quienes, 0, ...van].map(j => j && j.id + j.nombre).join();
      const acabo = l.t && !guardado(), era = l.m?.uid;
      if (acabo) { l.t = false; if (!quienes.some(j => j.id === l.u)) l.u = null; }        // el torneo ya no está en marcha: queda su equipo de ahora
      if (deQuien.dataset.f !== f) { deQuien.dataset.f = f; deQuien.replaceChildren(...quienes.map(j => h("option", { value: j.id, selected: !l.t && j.id === l.u }, j.nombre)),
        ...van.length ? [h("optgroup", { label: "Como están en el torneo" }, van.map(j => h("option", { value: "t" + j.id, selected: l.t && j.id === l.u }, `${j.nombre}, en el torneo`)))] : [], h("option", { value: A_MANO, selected: l.u === A_MANO }, "Ponerlo a mano")); }
      if (l.u === null) {
        const yo = quienes.find(j => j.id === P.datos().yo && j.estado.equipo.length), l2 = quienes.filter(j => j !== yo && j.estado.equipo.length);
        l.u = (turno ? l2[0] || yo : yo || l2[0])?.id ?? A_MANO; deQuien.value = l.u; elegirDe();
      } else if (acabo) { deQuien.value = clave(); elegirDe(era); }
      else if (l.t) {
        opciones();
        const m = equipo().find(x => x.uid === l.m?.uid);
        m ? alDia(m) : (pon(equipo().find(vale)), opciones(true));        // se ha vuelto a apuntar sin él
      } else if (l.u !== A_MANO) {
        opciones();
        const m = l.m && equipo().find(x => x.uid === l.m.uid);
        if (m && ["especie", "nivel", "objeto", "habilidad"].some(k => m[k] !== l.m[k])) pon(m); else if (m) l.m = m;
      }
    };
    l.nodo = h("section.panel.lado-calc", { "aria-label": turno ? "Segundo Pokémon" : "Primer Pokémon" }, h("div.campos", {}, deQuien, cual), cuerpo);
    return l;
  }

  const lados = []; lados.push(lado(0)); lados.push(lado(1));
  const salidas = [h("section.panel"), h("section.panel")], antes = h("p.suave.antes", { role: "status" }), avisa = h("p.suave");
  const caida = ({ tumba, decrece }) => {
    if (!tumba) return decrece ? "" : "No cae ni con 6 ataques";
    const [desde, seguro, p] = tumba;
    return desde === seguro ? desde === 1 ? "Lo tumba de un ataque" : `Lo tumba en ${desde} ataques` : `Lo tumba en ${desde} ${desde === 1 ? "ataque" : "ataques"} (${pct(p)} %)${seguro ? `, seguro en ${seguro}` : " o más"}`;
  };
  function fila(x, r, d, a) {
    if (r.estado || r.nota && r.min === undefined || r.eficacia === 0) return h("li.nada", {}, h("div", {}, h("b", {}, T.movimientos[x]), h("span.tipo.t" + a[0], {}, TIPOS[a[0]])), h("small", {}, r.estado ? "No quita PS" : r.porque || r.nota));
    const barra = h("span.pega", { "aria-hidden": "true" }, h("i", {}), h("i", {})), p = n => Math.min(100, n / d.est[0] * 100), pre = r.precision ?? a[3];
    barra.firstChild.style.width = p(r.max) + "%"; barra.lastChild.style.width = p(r.min) + "%";
    const cien = n => Math.round(n / d.est[0] * 1000) / 10;
    return h("li", {}, h("div", {}, h("b", {}, T.movimientos[x]), h("span.tipo.t" + r.tipo, {}, TIPOS[r.tipo]), h("b.num", {}, r.min === r.max ? `${r.min} PS` : `${r.min}–${r.max} PS`)), barra,
      h("small", {}, [`${(r.min === r.max ? [r.min] : [r.min, r.max]).map(n => cien(n).toLocaleString("es-ES")).join("–")} % de su vida`, caida(r), EFICACIA[r.eficacia], r.golpes, pre > 0 && pre < 100 && `Precisión ${pre} %`, r.nota].filter(Boolean).join(" · ")));
  }
  function calcular() {
    if (!lados[1]) return;
    const r = manda(), [a, b] = lados.map(l => l.listo(r)), mote = i => lados[i].m?.especie ? lados[i].m.mote || T.especies[lados[i].m.especie] : "";
    const nom = i => mote(i) + (mote(0) === mote(1) && lados[0].t !== lados[1].t ? lados[i].t ? " (en el torneo)" : " (ahora)" : "");
    [[a, b, 0], [b, a, 1]].forEach(([x, y, i]) => {
      salidas[i].hidden = !x || !y;
      if (!x || !y) return;
      const tabla = ataques.get(lados[i].u) || ataques.get(P.datos().yo) || [...ataques.values()][0], movs = [...new Set(x.movs.filter(Boolean))];
      const l = tabla && movs.map(n => { const m = tabla[n]; return [golpe(x, y, [n, ...m], r, { clima, critico }), n, m]; }).sort((p, q) => (q[0].media || 0) - (p[0].media || 0));
      salidas[i].replaceChildren(h("h3", {}, `${nom(i)} ataca a ${nom(1 - i)}`), !tabla ? h("p.suave", {}, "Faltan los datos de los ataques de su ROM.") : !l.length ? h("p.suave", {}, "Elige arriba qué ataques tiene.") : h("ul.golpes", {}, l.map(([z, n, m]) => fila(n, z, y, m))));
    });
    if (a && b) { const v = [rapidez(a, b, clima, r), rapidez(b, a, clima, r)]; antes.textContent = v[0] === v[1] ? `Van igual de rápidos (${v[0]}).` : `${nom(v[0] > v[1] ? 0 : 1)} es más rápido: ${Math.max(...v)} contra ${Math.min(...v)}.`; }
    antes.hidden = !a || !b;
    avisa.textContent = (reglas === "juego" ? "Con las reglas de HeartGold." : "Con las reglas de Showdown: hay tipo Hada, los críticos pegan ×1,5 y Acero ya no resiste Fantasma ni Siniestro.") + " Los ataques tienen la potencia de vuestra ROM, y no se cuentan los fallos." + (lados.some(l => genDe(l) === 0) ? " Es aproximado: hay una ROM con las estadísticas base aleatorias." : "");
  }

  const modo = h("div.fila.modo", { role: "group", "aria-label": "Con qué reglas" }), pintaModo = () => { modo.hidden = gen() === 4; modo.replaceChildren(...[["juego", "En el juego"], ["showdown", "En Showdown"]].map(([k, t]) => h("button", { "aria-pressed": String(k === reglas), onclick: () => { reglas = k; pintaModo(); calcular(); } }, t))); };
  const duelo = h("button", { onclick: () => { const d = P.datos(), x = rival(d); if (x) { lados[0].elige(d.yo, true); lados[1].elige(x.id, true); } } }), toca = h("div.fila", { hidden: true }, duelo);
  const nodo = h("div.caja.calcula", {}, h("p", {}, "Elige dos Pokémon, vuestros o puestos a mano, y verás cuánto se quitan con cada ataque."), toca, modo,
    h("div.duelo", {}, lados.map(l => l.nodo)),
    h("section.panel.fila.entorno", { "aria-label": "Combate" }, h("label", {}, "Clima", h("select", { onchange: e => { clima = e.target.value; calcular(); } }, op(CLIMAS, ""))), h("label.marca-si", {}, h("input", { type: "checkbox", onchange: e => { critico = e.target.checked; calcular(); } }), "Golpe crítico"), antes),
    h("div.duelo", {}, salidas), avisa, listas);
  let pedidos = "";
  return { nodo, actualiza() {
    const x = rival(P.datos()); toca.hidden = !x; if (x) duelo.textContent = `Tú contra ${x.nombre}, en el torneo`;
    pintaModo(); lados.forEach(l => l.actualiza());
    G || fetch("/generaciones.json").then(r => r.json()).then(g => { G = g; calcular(); }, () => {});
    const js = P.datos().jugadores.filter(j => j.rom && j.estado).map(j => j.id);
    if (js.join() !== pedidos) { pedidos = js.join(); js.forEach(u => P.saber(u).then(s => { if (s.ataques.length) { ataques.set(u, s.ataques); calcular(); } else pedidos = ""; })); }
    calcular();
  } };
}

// La versión y sus novedades, para la web y para la app. La primera de novedades.json es la actual.
const lista = await fetch("/novedades.json").then(r => r.json()).catch(() => []);
export const version = lista[0]?.version || "";
const K = "novedades", vista = () => { try { return localStorage.getItem(K); } catch { return version; } };

/** Botón con la versión. Lleva una marca hasta que se abren las novedades. */
export const botonVersion = (h, abrir) => version && h("button.version" + (vista() === version ? "" : ".nueva"), { title: "Novedades", "aria-label": `Versión ${version}. Ver novedades`, onclick: abrir }, `v${version}`);

/** El código es público: cualquiera puede mirar cómo está hecho. */
export const enlaceCodigo = h => h("a.codigo", { href: "https://github.com/JuegadorX/SincroLocke", target: "_blank", rel: "noopener noreferrer" }, "Código en GitHub");

export function novedades(h, volver) {
  try { localStorage.setItem(K, version); } catch { /* sin almacenamiento, la marca seguirá saliendo */ }
  const fecha = f => new Date(f + "T12:00").toLocaleDateString("es-ES", { day: "numeric", month: "long", year: "numeric" });
  return h("section.novedades", {}, h("div.fila.entre", {}, h("h1", {}, "Novedades"), volver), h("p.suave", {}, "Sincrolocke es de código abierto: puedes ver cómo está hecho. ", enlaceCodigo(h)), lista.map((x, i) => h("article.panel", {},
    h("div.fila", {}, h("span.version" + (i ? "" : ".actual"), {}, `v${x.version}`), h("h2", {}, x.titulo), h("small", {}, fecha(x.fecha))), h("ul", {}, x.cambios.map(c => h("li", {}, c))))));
}

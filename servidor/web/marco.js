// La cabecera, igual en la web y en la app para jugar.
import { botonVersion } from "/novedades.js";

function botonTema(h) {
  const raiz = document.documentElement.classList, b = h("button.liso.tema", { onclick: () => { raiz.toggle("claro"); try { localStorage.setItem("tema", raiz.contains("claro") ? "claro" : "oscuro"); } catch { /* valdrá hasta recargar */ } pon(); } });
  const pon = () => { const claro = raiz.contains("claro"); b.textContent = claro ? "☾\uFE0E" : "☀\uFE0E"; b.title = claro ? "Modo oscuro" : "Modo claro"; b.setAttribute("aria-label", b.title); };
  pon(); return b;
}

/** `nombre`: quién ha entrado. `salir`: cierra su sesión. */
export function cabecera(h, nombre, salir) {
  document.querySelector("#cabecera").replaceChildren(...[h("a.marca", { href: "#", title: "Todos los lockes" }, h("img", { src: "/icono.svg", alt: "" }), "Sincrolocke"), botonVersion(h, () => { location.hash = "novedades"; }), h("span.hueco"), botonTema(h),
    nombre && h("span.suave", {}, nombre), nombre && h("button.liso", { title: "Cerrar sesión", onclick: salir }, h("span.largo", {}, "Cerrar sesión"), h("span.corto", {}, "Salir"))].filter(Boolean));
}
export const volverALista = h => h("a.volver", { href: "#" }, "← Todos los lockes");

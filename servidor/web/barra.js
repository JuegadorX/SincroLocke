// Una Poké Ball que rueda por un camino para pasar de lado a lado lo que no cabe. Solo sale si hace falta.

/** `caja`: lo que se desplaza. Por debajo es un control normal: va con el dedo, el ratón y las flechas. */
export function barra(h, caja, nombre) {
  const bola = h("input.rueda", { type: "range", min: 0, max: 1000, value: 0, "aria-label": nombre, hidden: true, oninput: () => { caja.scrollLeft = bola.value / 1000 * tope(); gira(); } });
  const tope = () => caja.scrollWidth - caja.clientWidth;
  const gira = () => {
    const p = bola.value / 1000, largo = Math.max(0, bola.clientWidth - 30);
    bola.style.setProperty("--va", `${15 + p * largo}px`);
    bola.style.setProperty("--giro", `${Math.round(p * largo / 15 * 57.3)}deg`);      // lo que rodaría una bola de verdad
  };
  const pon = () => {
    const t = tope();
    bola.hidden = t < 8;
    if (bola.hidden) return;
    const v = Math.round(caja.scrollLeft / t * 1000);
    if (Math.abs(v - bola.value) > 1) bola.value = v;
    gira();
  };
  caja.addEventListener("scroll", pon, { passive: true });
  const mira = new ResizeObserver(pon);
  mira.observe(caja);
  return { nodo: bola, pon, cerrar: () => mira.disconnect() };
}

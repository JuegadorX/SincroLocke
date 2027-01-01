/**
 * Entrega una copia de la partida: en el móvil, con el menú de compartir; en el ordenador, a Descargas. Devuelve qué decirle al jugador, o "" si ha cancelado.
 * Chrome dice que puede compartir un .sav y luego no deja, así que, si compartir falla, también se descarga.
 */
export async function entregar(f, { movil, bajar, nav = navigator }) {
  if (movil && nav.canShare?.({ files: [f] })) {
    try { await nav.share({ files: [f] }); return "Copia hecha."; } catch (e) { if (e.name === "AbortError") return ""; }
  }
  bajar(f);
  return "Copia hecha. La tienes en Descargas.";
}

// Las menciones del chat: @usuario, @everyone y @all. El servidor usa la misma regla (`menciona`, en app.py).
export const TODOS = ["everyone", "all", "todos"];
const ARROBA = /(^|[^A-Za-z0-9_@-])@([A-Za-z0-9_-]{3,20})(?![A-Za-z0-9_-])/g;       // sin (?<!…): los iPhone anteriores a iOS 16.4 no lo entienden

/** Parte un mensaje en trozos: [texto, a quién menciona en minúsculas o null]. */
export function trozos(texto, nombres) {
  const hay = new Set([...TODOS, ...nombres.map(n => n.toLowerCase())]), r = [];
  let i = 0;
  for (const m of texto.matchAll(ARROBA)) {
    const quien = [m[2], m[2].replace(/[-_]+$/, "")].find(x => hay.has(x.toLowerCase()));
    if (!quien) continue;
    const de = m.index + m[1].length, fin = de + 1 + quien.length;
    if (de > i) r.push([texto.slice(i, de), null]);
    r.push([texto.slice(de, fin), quien.toLowerCase()]);
    i = fin;
  }
  if (i < texto.length) r.push([texto.slice(i), null]);
  return r;
}
/** ¿Alguno de esos trozos es para él? */
export const esPara = (t, nombre) => t.some(([, a]) => a && (TODOS.includes(a) || a === nombre?.toLowerCase()));

/** Lo que se está escribiendo tras una @, justo antes del cursor, y quién encaja. null si no hay ninguna. */
export function sugerencias(antes, nombres) {
  const m = antes.match(/(?:^|[^A-Za-z0-9_@-])@([A-Za-z0-9_-]*)$/);
  if (!m) return null;
  return { desde: antes.length - m[1].length, escrito: m[1], valen: [...nombres, "everyone", "all"].filter(n => n.toLowerCase().startsWith(m[1].toLowerCase())) };
}

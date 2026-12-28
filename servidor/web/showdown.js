// Convierte un equipo en el texto que importa Pokémon Showdown.
const NATURALEZAS = ["Hardy", "Lonely", "Brave", "Adamant", "Naughty", "Bold", "Docile", "Relaxed", "Impish", "Lax", "Timid", "Hasty", "Serious", "Jolly",
  "Naive", "Modest", "Mild", "Quiet", "Bashful", "Rash", "Calm", "Gentle", "Sassy", "Careful", "Quirky"];
const ORDEN = [["HP", 0], ["Atk", 1], ["Def", 2], ["SpA", 4], ["SpD", 5], ["Spe", 3]];           // el juego guarda la velocidad en medio
const PODER = ["Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost", "Steel", "Fire", "Water", "Grass", "Electric", "Psychic", "Ice", "Dragon", "Dark"];
const PODER_OCULTO = 237, POR_AMISTAD = [216, 218];

const reparto = (v, normal) => ORDEN.filter(([, i]) => v[i] !== normal).map(([n, i]) => `${v[i]} ${n}`).join(" / ");
const tipoPoder = iv => PODER[Math.floor(iv.reduce((s, x, i) => s + ((x & 1) << i), 0) * 15 / 63)];
const plano = x => x.normalize("NFD").toUpperCase().replace(/[^A-Z0-9♀♂]/g, "");

export function exportar(equipo, muertos, T, S, gen) {
  const avisos = [], fuera = [], vivos = [];
  const nombre = m => m.mote || T.especies[m.especie];
  for (const m of equipo) (m.huevo || muertos.has(m.uid) ? fuera : vivos).push(m);
  if (fuera.length) avisos.push(`No van en el equipo: ${fuera.map(m => m.huevo ? "un huevo" : `${nombre(m)} (muerto)`).join(", ")}.`);

  const texto = vivos.map(m => {
    const especie = S.formas[m.especie]?.[m.forma] || S.especies[m.especie];
    // En una importación, estos signos tienen significado propio
    const mote = m.mote.replace(/[|@()[\],\n\r]/g, "").trim().slice(0, 18);
    const objeto = m.objeto ? S.objetos[m.objeto] : "";
    if (m.objeto && !objeto) avisos.push(`${nombre(m)} lleva ${T.objetos[m.objeto] || "un objeto"}, que no existe en Showdown: va sin objeto.`);
    if (m.movs.some(x => POR_AMISTAD.includes(x)) && m.amistad === undefined) avisos.push(`Ajusta a mano la felicidad de ${nombre(m)}: sus movimientos dependen de ella y su lanzador es antiguo.`);
    if (gen >= 6 && S.hada.includes(m.especie)) avisos.push(`${nombre(m)} será de tipo Hada en Showdown, y en vuestro juego no lo es.`);
    if (gen >= 6) for (const x of m.movs) if (S.movHada.includes(x)) avisos.push(`${T.movimientos[x]} (${nombre(m)}) será de tipo Hada en Showdown.`);
    const ev = reparto(m.evs, 0), iv = reparto(m.ivs, 31);
    return [
      (mote && plano(mote) !== plano(T.especies[m.especie]) ? `${mote} (${especie})` : especie) + ([" (M)", " (F)"][m.genero] || "") + (objeto ? ` @ ${objeto}` : ""),
      `Ability: ${S.habilidades[m.habilidad] || "No Ability"}`,
      `Level: ${m.nivel}`,
      m.shiny && "Shiny: Yes",
      m.amistad !== undefined && m.amistad !== 255 && `Happiness: ${m.amistad}`,
      ev && `EVs: ${ev}`,
      `${NATURALEZAS[m.naturaleza]} Nature`,
      iv && `IVs: ${iv}`,
      ...m.movs.filter(x => S.movimientos[x]).map(x => `- ${S.movimientos[x]}${x === PODER_OCULTO ? ` [${tipoPoder(m.ivs)}]` : ""}`),
    ].filter(Boolean).join("\n");
  }).join("\n\n");
  return { texto, avisos: [...new Set(avisos)] };
}

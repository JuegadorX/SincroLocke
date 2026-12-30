// Pasa a nivel las evoluciones por intercambio de unas ROM de HeartGold/SoulSilver ya randomizadas. Las originales no se tocan.
//   node herramientas/evoluciones.mjs original.nds carpeta_con_las_roms carpeta_nueva
// En la carpeta nueva deja las ROM cambiadas y `cambio.roms`, que se instala con: sudo sincrolocke-gestion cambiar-roms NÚMERO < cambio.roms
import fs from "node:fs"; import path from "node:path";
import { crearParche, fichero, piezas } from "../servidor/web/parche.js";

const NIVEL = 4, INTERCAMBIO = 5, INTERCAMBIO_CON_OBJETO = 6, NIVEL_AZAR_A = 11, NIVEL_AZAR_B = 12, OBJETO_DE_DIA = 18, OBJETO_DE_NOCHE = 19, HUECOS = 7;
const A_NIVEL = { 61: 37, 64: 37, 67: 37, 75: 37, 93: 37, 95: 30, 112: 48, 117: 40, 123: 35, 125: 42, 126: 42, 137: 30, 233: 45, 356: 46, 366: 30 };

/** Cambia la tabla dentro de la propia ROM. Devuelve las especies tocadas. */
export function evolucionesANivel(rom) {
  const evo = piezas(fichero(rom, "a/0/3/4")), tocadas = [];
  for (let p = 1; p <= 493; p++) {
    const d = evo(p), v = new DataView(d.buffer, d.byteOffset, d.length), lee = i => [0, 2, 4].map(k => v.getUint16(i * 6 + k, true));
    const pon = (i, ...x) => x.forEach((n, k) => v.setUint16(i * 6 + 2 * k, n, true));
    const van = [...Array(HUECOS).keys()].filter(i => [INTERCAMBIO, INTERCAMBIO_CON_OBJETO].includes(lee(i)[0]));
    if (!van.length) continue;
    tocadas.push(p);
    if (p === 366) van.forEach((i, k) => pon(i, [NIVEL_AZAR_A, NIVEL_AZAR_B][k], A_NIVEL[p], lee(i)[2]));   // Clamperl: una u otra, como Wurmple
    else if (p === 79) {                                // Slowpoke ya evoluciona por nivel a Slowbro: a Slowking, subiendo de nivel con la Roca del Rey puesta
      const [i] = van, [, objeto, a] = lee(i), libre = [...Array(HUECOS).keys()].find(k => k > i && !lee(k)[0]);
      pon(i, OBJETO_DE_DIA, objeto, a); pon(libre, OBJETO_DE_NOCHE, objeto, a);
    } else if (A_NIVEL[p] && van.length === 1) pon(van[0], NIVEL, A_NIVEL[p], lee(van[0])[2]);
    else throw Error(`No sé qué hacer con la especie ${p}`);
  }
  return tocadas;
}

const sha = async d => Buffer.from(await crypto.subtle.digest("SHA-256", d)).toString("hex");

if (process.argv[1] && path.resolve(process.argv[1]) === path.resolve(import.meta.filename)) {
  const [original, de, a] = process.argv.slice(2);
  if (!a || path.resolve(de) === path.resolve(a)) { console.error("Uso: node herramientas/evoluciones.mjs original.nds carpeta_con_las_roms carpeta_nueva"); process.exit(1); }
  fs.mkdirSync(a, { recursive: true });
  const base = new Uint8Array(fs.readFileSync(original)), roms = [], parches = [];
  for (const f of fs.readdirSync(de).filter(f => f.endsWith(".nds"))) {
    const rom = new Uint8Array(fs.readFileSync(path.join(de, f))), antes = await sha(rom), n = evolucionesANivel(rom).length;
    if (!n) { console.log(`${f}: no hay nada que cambiar`); continue; }
    const p = await crearParche(base, rom), d = Buffer.from(await p.parche.arrayBuffer());
    fs.writeFileSync(path.join(a, f), rom, { flag: "wx" });
    roms.push({ antes, base_sha: p.base, final_sha: p.final, final_tam: p.tam, parche_sha: await sha(d), tam: d.length }); parches.push(d);
    console.log(`${f}: ${n} especies`);
  }
  if (roms.length) fs.writeFileSync(path.join(a, "cambio.roms"), Buffer.concat([Buffer.from(JSON.stringify(roms) + "\n"), ...parches]), { flag: "wx" });
}

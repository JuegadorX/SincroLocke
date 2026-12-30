// Saca de unas ROM ya hechas a qué nivel aprende movimientos cada Pokémon y cómo evoluciona, para enseñarlo en la web. Las ROM no se tocan.
//   node herramientas/aprende.mjs aprende.json carpeta_con_las_roms [otra_carpeta…]
// Se instala con: sudo sincrolocke-gestion aprende < aprende.json
import fs from "node:fs"; import path from "node:path"; import { createHash } from "node:crypto";
import { aprende } from "../servidor/web/parche.js";

const [salida, ...carpetas] = process.argv.slice(2);
if (!carpetas.length || salida.endsWith(".nds")) { console.error("Uso: node herramientas/aprende.mjs aprende.json carpeta_con_las_roms [otra_carpeta…]"); process.exit(1); }
const roms = new Map();
for (const f of carpetas.flatMap(c => fs.readdirSync(c).filter(f => f.endsWith(".nds")).map(f => path.join(c, f)))) {
  const rom = new Uint8Array(fs.readFileSync(f)), final_sha = createHash("sha256").update(rom).digest("hex");
  roms.set(final_sha, { final_sha, ...aprende(rom) });
  console.log(f);
}
fs.writeFileSync(salida, JSON.stringify([...roms.values()]), { flag: "wx" });
console.log(`${roms.size} ROM en ${salida}`);

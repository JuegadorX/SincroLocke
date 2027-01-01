// La decoración de Año Nuevo: nieve, fuegos artificiales, luces y un gorro. Sale sola el 1 de enero y se quita al día siguiente.
const DIAS = [[1, 1]];                                 // [mes, día]

/** El año que se celebra hoy, o 0 si no es fiesta. */
export const fiesta = (d = new Date()) => DIAS.some(([m, n]) => m === d.getMonth() + 1 && n === d.getDate()) ? d.getFullYear() : 0;

/** Viste la cabecera. Se llama cada vez que se pinta. */
export function vestir(h, cabecera) {
  const a = fiesta();
  cabecera.classList.toggle("fiesta", !!a);
  document.querySelector("#feliz")?.remove();
  if (!a) return;
  cabecera.querySelector(".marca").prepend(h("img.gorro", { src: "/gorro.svg", alt: "" }));
  cabecera.after(h("p", { id: "feliz" }, `¡Feliz ${a}!`));
}

const COLORES = ["#ffd566", "#ff6f91", "#6fe3ff", "#8dff9a", "#c49bff", "#ff9f5a"], CHISPAS = 22, VIDA = 24;
const azar = (a, b) => a + Math.random() * (b - a);

/** Nieve y cohetes en píxeles gordos, para el lienzo del fondo. `claro`: con qué se ven los copos en cada tema. */
export function nieve(W, H, claro) {
  const copo = y => ({ x: azar(0, W), y: y ?? azar(0, H), v: azar(.5, 1.3), f: azar(0, 9), g: Math.random() < .3 ? 2 : 1 });
  const copos = Array.from({ length: Math.min(160, 30 + W / 3) }, () => copo());
  const cohete = (edad = -azar(6, 14)) => ({ x: azar(W * .06, W * .94), y: azar(H * .08, H * .7), r: azar(9, 17), c: COLORES[azar(0, COLORES.length) | 0], e: edad });
  const cohetes = [cohete(8), cohete(-2), cohete(-12)];
  return c => {
    for (const [i, o] of cohetes.entries()) {
      o.e++;
      if (o.e < 0) {                                   // sube
        c.fillStyle = "#fff6cf"; for (let k = 0; k < 4; k++) { c.globalAlpha = .9 - k * .2; c.fillRect(o.x | 0, o.y - o.e * 4 + k | 0, 1, 1); }
      } else if (o.e > VIDA) cohetes[i] = cohete();
      else {
        const t = o.e / VIDA, r = o.r * (1 - (1 - t) ** 3); c.fillStyle = o.c;
        for (let k = 0; k < CHISPAS; k++) {
          const a = k / CHISPAS * 2 * Math.PI, q = k % 2 ? r : r * .6;
          for (let z = 0; z < 2; z++) { c.globalAlpha = Math.max(0, (1 - t) * (z ? .45 : 1)); c.fillRect(o.x + Math.cos(a) * (q - z * 2) | 0, o.y + Math.sin(a) * (q - z * 2) + t * t * 7 | 0, 1, 1); }
        }
        if (o.e < 3) { c.globalAlpha = .8; c.fillRect((o.x | 0) - 1, (o.y | 0) - 1, 3, 3); }
      }
    }
    c.fillStyle = claro ? "#7f97d6" : "#fff";
    for (const o of copos) {
      o.f += .08; o.y += o.v; o.x += Math.sin(o.f) * .35;
      if (o.y > H) Object.assign(o, copo(-2));
      c.globalAlpha = o.g === 2 ? .6 : .5; c.fillRect(o.x | 0, o.y | 0, o.g, o.g);
    }
    c.globalAlpha = 1;
  };
}

// El fondo: un cielo con degradado tramado, montes y algo de vida (nubes, estrellas, luciérnagas u hojas), pintado en píxeles gordos.
// Va a 10 imágenes por segundo y se para mientras se juega, con la pestaña oculta o si el sistema pide menos movimiento.
import { fiesta, nieve } from "/fiesta.js";

const lienzo = document.createElement("canvas"), c = lienzo.getContext("2d"), quieto = matchMedia("(prefers-reduced-motion: reduce)");
lienzo.className = "cielo"; lienzo.setAttribute("aria-hidden", "true"); document.body.prepend(lienzo);
const TRAMA = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5], PASOS = 20;
const NUBES = [["   ####   ", " ######## ", "##########"], ["     #####      ", "  ##########    ", "############### ", "################"], ["  ###  ", "#######"]];
let W = 0, H = 0, base = null, tono = {}, entrada = false, estrellas = [], nubes = [], motas = [], nevada = null, n = 0, reloj = 0;

const azar = (a, b) => a + Math.random() * (b - a), veces = (k, f) => Array.from({ length: Math.round(k) }, f);
const rgb = x => [1, 3, 5].map(i => parseInt(x.slice(i, i + 2), 16));
const mota = () => ({ x: azar(0, W), y: azar(H * .3, H), f: azar(0, 9), v: azar(.5, 1.2) });

function preparar() {
  const css = getComputedStyle(document.documentElement), v = x => css.getPropertyValue(x).trim(), ancho = innerWidth, p = ancho < 700 ? 3 : 4;
  entrada = document.body.classList.contains("entrada");
  tono = { cielo: v("--cielo").split(/\s*,\s*/).map(rgb), montes: v("--montes").split(/\s*,\s*/), nube: v("--nube"), noche: entrada || v("--noche") === "1" };
  W = lienzo.width = Math.ceil(lienzo.clientWidth / p); H = lienzo.height = Math.ceil(lienzo.clientHeight / p);
  if (!W || !H) return;
  estrellas = tono.noche ? veces(W * H / 900, () => ({ x: Math.random() * W | 0, y: Math.random() ** 1.5 * H * (entrada ? .25 : .6) | 0, f: azar(0, 60) | 0 })) : [];
  nubes = entrada ? [] : veces(Math.max(3, W / 80), (_, i) => ({ s: NUBES[i % 3], x: azar(0, W), y: azar(.04, .5) * H | 0, v: azar(.04, .13), g: i % 2 + 2 }));
  motas = veces(Math.min(34, 8 + W / 14), mota);
  nevada = fiesta() ? nieve(W, H, !tono.noche) : null;
  base = null; if (entrada) return;
  base = document.createElement("canvas"); base.width = W; base.height = H;
  const b = base.getContext("2d"), im = b.createImageData(W, H), tramos = tono.cielo.length - 1;
  const paso = Array.from({ length: PASOS + 1 }, (_, i) => { const t = i / PASOS * tramos, k = Math.min(tramos - 1, t | 0); return tono.cielo[k].map((x, j) => x + (tono.cielo[k + 1][j] - x) * (t - k)); });
  for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i += 4) { const q = paso[Math.min(PASOS, y / H * PASOS + TRAMA[y % 4 * 4 + x % 4] / 16 | 0)]; im.data[i] = q[0]; im.data[i + 1] = q[1]; im.data[i + 2] = q[2]; im.data[i + 3] = 255; }
  b.putImageData(im, 0, 0);
  tono.montes.forEach((color, k) => {
    for (let x = 0; x < W; x++) { const alto = H * (.2 - k * .09) + Math.sin(x / (31 - k * 9) + k * 2) * 7 + Math.sin(x / 11 + k) * 2.5 + (k && x * 7 % 5 < 2 ? 2 : 0); b.fillStyle = color; b.fillRect(x, H - alto | 0, 1, H); if (nevada) { b.fillStyle = tono.noche ? "#675d9f" : "#eef2ff"; b.fillRect(x, H - alto | 0, 1, 2 + (x * 5 % 3)); } }
  });
}

function pintar() {
  if (!W || !H) return;
  c.clearRect(0, 0, W, H); if (base) c.drawImage(base, 0, 0);
  c.fillStyle = "#fff"; for (const e of estrellas) { const t = (n + e.f) % 60; c.globalAlpha = t < 3 ? 1 : t < 8 ? .7 : .35; c.fillRect(e.x, e.y, 1, 1); if (t < 2) { c.globalAlpha = .4; c.fillRect(e.x - 1, e.y, 3, 1); c.fillRect(e.x, e.y - 1, 1, 3); } }
  c.globalAlpha = 1; c.fillStyle = tono.nube;
  for (const o of nubes) { o.x += o.v; if (o.x > W) o.x = -o.s[0].length * o.g; o.s.forEach((fila, j) => { const a = fila.search("#"), z = fila.lastIndexOf("#") + 1; c.fillRect((o.x | 0) + a * o.g, o.y + j * o.g, (z - a) * o.g, o.g); }); }
  if (tono.noche && n % 130 < 9) {                                            // una estrella fugaz de vez en cuando
    const k = n % 130, x = (n / 130 | 0) * 97 % W + k * 4, y = 6 + k * 2; c.fillStyle = "#fff6cf"; for (let i = 0; i < 5; i++) { c.globalAlpha = .8 - i * .16; c.fillRect(x - i * 2, y - i, 2, 1); }
  }
  if (nevada) return nevada(c);
  motas.forEach((m, i) => {
    m.f += .12 * m.v;
    if (tono.noche) { m.x += Math.sin(m.f) * .35; m.y -= .12 * m.v; const luz = Math.sin(m.f * 1.7); c.fillStyle = "#ffe27a"; c.globalAlpha = luz > .2 ? .95 : luz > -.4 ? .45 : .1; c.fillRect(m.x | 0, m.y | 0, 1, 1); if (luz > .6) { c.globalAlpha = .22; c.fillRect((m.x | 0) - 1, (m.y | 0) - 1, 3, 3); } }
    else { m.x += .45 * m.v; m.y += .22 * m.v + Math.sin(m.f) * .2; c.globalAlpha = .85; c.fillStyle = i % 3 ? "#ef7fa6" : "#58b273"; Math.sin(m.f * 1.3) > 0 ? c.fillRect(m.x | 0, m.y | 0, 2, 1) : c.fillRect(m.x | 0, m.y | 0, 1, 2); }
    if (m.y < H * .2 || m.y > H || m.x > W || m.x < -2) Object.assign(m, mota(), tono.noche ? { y: H - 2 } : { x: 0, y: azar(0, H) });
  });
  c.globalAlpha = 1;
}

function marcha() {
  clearTimeout(reloj);
  if (document.hidden || document.body.classList.contains("jugando")) return;
  n++; pintar();
  if (!quieto.matches) reloj = setTimeout(() => requestAnimationFrame(marcha), 100);
}
const empezar = () => { preparar(); marcha(); };
new ResizeObserver(empezar).observe(lienzo);
new MutationObserver(() => { if (document.body.classList.contains("entrada") !== entrada) preparar(); marcha(); }).observe(document.body, { attributeFilter: ["class"] });
new MutationObserver(empezar).observe(document.documentElement, { attributeFilter: ["class"] }); quieto.addEventListener("change", empezar); document.addEventListener("visibilitychange", marcha);

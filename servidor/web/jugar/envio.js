// Manda la partida al servidor. Lo que no sale se guarda y se reintenta.
import { leer, poner } from "./almacen.js";
import { pedir, SinRed } from "./red.js";

const deRegalos = s => s.tipo === "regalo" || s.tipo === "gastada";

export class Envio {
  constructor({ id, clave, token, avisa, corta, alChat = () => {}, alMencion = () => {}, alDecir = () => {} }) {
    Object.assign(this, { alChat, alMencion, alDecir, kChat: "chat/" + clave, kMencion: "mencion/" + clave, ruta: `/cliente/lockes/${id}/datos`, k: "cola/" + clave, token, avisa, corta, turno: undefined, cola: [], estado: null, cajas: null, seguido: false, cortado: false, fin: false });
    this.mandado = { fijo: null, cajas: null, t: -Infinity };
    this.despierta = () => {};
  }

  async abrir() {
    const c = await leer(this.k);
    this.leido = await leer(this.kChat);
    this.mencion = await leer(this.kMencion) || 0;      // la última que ya ha salido en pantalla
    if (Array.isArray(c)) this.cola = c.slice(0, 2000);
    this.ciclo();
  }

  guardar() { return poner(this.k, this.cola).catch(() => {}); }

  /** El jugador ha visto el chat hasta ese mensaje. */
  lee(id) { this.leido = Math.max(id, this.leido || 0); this.alChat(0); poner(this.kChat, this.leido).catch(() => {}); }

  apunta(estado, sucesos, cajas) {
    const otro = this.estado?.mapa !== estado.mapa;
    this.estado = estado;
    if (cajas) this.cajas = cajas;
    if (sucesos.some(deRegalos)) this.dados = (this.dados || 0) + 1;
    if (sucesos.length) { this.cola.push(...sucesos); this.guardar(); }
    if (sucesos.length || otro) this.despierta();       // al cambiar de sitio también: hay que saber si falta el Pokémon de esa ruta
  }

  /** Un envío. `urgente`: la app se va a segundo plano, así que tiene que ser pequeño y sobrevivir a la página. */
  async mandar(urgente) {
    const { estado, cajas } = this, sucesos = this.cola.slice(0, urgente ? 40 : 100), dados = this.dados;
    if (!estado || this.cortado) return;
    const datos = { seguido: this.seguido, trucos: false, estado, sucesos, turno: this.turno };
    if (!urgente && cajas && cajas !== this.mandado.cajas) datos.cajas = cajas;
    const r = await pedir(`${this.ruta}?leido=${this.leido ?? 0}`, { token: this.token, datos, urgente });
    if (this.leido === undefined) this.lee(r.ultimo || 0);        // la primera vez, lo que ya había no cuenta como nuevo
    else {
      this.alChat(r.nuevos || 0);
      const m = urgente ? [] : (r.menciones || []).filter(x => x.id > Math.max(this.mencion, this.leido));
      m.forEach(this.alMencion);
      if (m.length) { this.mencion = m.at(-1).id; poner(this.kMencion, this.mencion).catch(() => {}); }
    }
    this.mandado = { fijo: fijo(estado), cajas: datos.cajas || this.mandado.cajas, t: performance.now() };
    this.seguido = true;
    const enviados = new Set(sucesos);
    this.cola = this.cola.filter(s => !enviados.has(s));
    if (!urgente) this.alDecir(r, dados !== this.dados || this.cola.some(deRegalos));       // si ha recibido alguno desde que se mandó, lo que diga de los regalos ya no vale
    if (sucesos.length) await this.guardar();
    this.avisa("bien", `En directo. Último envío a las ${new Date().toLocaleTimeString("es-ES")}.`);
  }

  async ciclo() {
    let espera = 2000;
    while (!this.fin) {
      await new Promise(si => { const r = setTimeout(si, espera); this.despierta = () => { clearTimeout(r); si(); }; });
      const m = this.mandado;
      if (this.fin || !this.estado || !(this.cola.length || fijo(this.estado) !== m.fijo || this.cajas !== m.cajas || performance.now() - m.t > 10000)) continue;
      try { await this.mandar(); espera = 2000; }
      catch (e) {
        if (!(e instanceof SinRed) && e.codigo === 401) {
          this.cortado = this.fin = true;
          this.avisa("mal", "Tu sesión ha caducado. Sal y vuelve a entrar: lo que juegues ahora no se envía.");
        } else if (e.codigo === 409) {
          this.cortado = this.fin = true;
          this.corta();
        } else if (e instanceof SinRed) {
          espera = Math.min(espera * 2, 30000);
          this.avisa("regular", "Sin conexión. Lo guardo todo y lo envío en cuanto vuelva.");
        } else {
          espera = 30000;
          this.avisa("mal", "El servidor no acepta los datos: " + e.message);
        }
      }
    }
  }

  /** Al salir del todo: intenta vaciar la cola, pero sin hacer esperar. */
  async acabar() {
    this.fin = true; this.despierta();
    try { do await this.mandar(); while (this.cola.length); } catch { /* saldrá la próxima vez */ }
  }
}
// El reloj del juego cambia cada segundo: por sí solo no merece un envío
const fijo = e => JSON.stringify({ ...e, tiempo: 0 });

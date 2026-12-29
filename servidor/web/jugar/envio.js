// Manda la partida al servidor. Lo mismo que Sesion._enviar en cliente/nucleo.py: lo que no sale se guarda y se reintenta.
import { leer, poner } from "./almacen.js";
import { pedir, SinRed } from "./red.js";

export class Envio {
  constructor({ id, clave, token, avisa, corta }) {
    Object.assign(this, { ruta: `/cliente/lockes/${id}/datos`, k: "cola/" + clave, token, avisa, corta, turno: undefined, cola: [], estado: null, cajas: null, seguido: false, cortado: false, fin: false });
    this.mandado = { fijo: null, cajas: null, t: -Infinity };
    this.despierta = () => {};
  }

  async abrir() {
    const c = await leer(this.k);
    if (Array.isArray(c)) this.cola = c.slice(0, 2000);
    this.ciclo();
  }

  guardar() { return poner(this.k, this.cola).catch(() => {}); }

  apunta(estado, sucesos, cajas) {
    this.estado = estado;
    if (cajas) this.cajas = cajas;
    if (sucesos.length) { this.cola.push(...sucesos); this.guardar(); this.despierta(); }
  }

  /** Un envío. `urgente`: la app se va a segundo plano, así que tiene que ser pequeño y sobrevivir a la página. */
  async mandar(urgente) {
    const { estado, cajas } = this, sucesos = this.cola.slice(0, urgente ? 40 : 100);
    if (!estado || this.cortado) return;
    const datos = { seguido: this.seguido, trucos: false, estado, sucesos, turno: this.turno };
    if (!urgente && cajas && cajas !== this.mandado.cajas) datos.cajas = cajas;
    await pedir(this.ruta, { token: this.token, datos, urgente });
    this.mandado = { fijo: fijo(estado), cajas: datos.cajas || this.mandado.cajas, t: performance.now() };
    this.seguido = true;
    const enviados = new Set(sucesos);
    this.cola = this.cola.filter(s => !enviados.has(s));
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

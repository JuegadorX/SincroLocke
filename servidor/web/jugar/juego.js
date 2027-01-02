// Una partida en marcha: emulador, pantallas, sonido, guardado y vigilancia.
import { borrar, cargarRom, leer, poner } from "./almacen.js";
import { ajustes } from "./botones.js";
import { Casino } from "./casino.js";
import { Controles } from "./controles.js";
import { Emision } from "./emision.js";
import { Envio } from "./envio.js";
import { Cerrado, curvas, Partida, TAM, Vigilante } from "./lector.js";
import { ajustar, anda, CARAMELO, cuantos, descolocados, DESTELLO, devolver, elegir, ensenan, meter, pesca, recolocar, REPARTIR, sitio } from "./regalos.js";
import { decidir, desempaquetar, empaquetar, ganaLocal, gunzip, gzip, gzipAparte, leerPartida, Nube } from "./nube.js";

const PASO = 1000 / 59.8261, SAV = 524288;
const TOPE = [31, 100];                                  // ms de trabajo por imagen al acelerar. Los móviles justos, o con ahorro de batería, necesitan más de los 16 de una pantalla
const CADA_PUNTO = 60000, CADA_SUBIDA = 170000;        // autoguardado en el dispositivo y copia en el servidor (unos 2 MB)
const VERSION = 1;                                    // súbela si cambia el emulador: los puntos guardados con otro no sirven

export class Juego {
  /** Se crea dentro de la pulsación de «Jugar»: el iPhone solo deja sonar lo que nace de un toque. */
  constructor({ locke, clave, token, lienzos, zona, avisa, para, corta, alAcelerar, alMirar, alChat, alMencion, recuerda }) {
    Object.assign(this, { locke, clave, avisa, para, marcha: false, listo: false, roto: false, velocidad: 100, veces: 1, cuesta: 0, alAcelerar, recuerda, dar: [], devolver: false, devuelto: false });
    this.lienzos = lienzos.map(c => c.getContext("2d", { alpha: false }));
    this.imagenes = this.lienzos.map(c => c.createImageData(256, 192));
    this.mandos = new Controles(zona, lienzos[1], () => this.acelerar());
    const cortar = () => { if (this.roto) return; this.roto = true; this.parar(); this.audio?.suspend().catch(() => {}); corta(); };
    this.envio = new Envio({ id: locke.id, clave, token, avisa, alChat, alMencion, alDecir: (r, tarde) => this.oye(r, tarde), corta: cortar });
    this.emision = new Emision(this, { id: locke.id, token, alMirar });
    this.nube = new Nube({ id: locke.id, clave, token, corta: cortar });
    try { this.audio = new AudioContext({ latencyHint: "interactive" }); this.audio.resume(); } catch { this.audio = null; }
  }

  async abrir(avisa) {
    const ficha = await leer("rom/" + this.clave);
    this.sha = ficha.sha; this.valen = [this.sha, ...(this.locke.antes || "").split(",")];      // también los puntos de ROM anteriores compatibles
    avisa("Buscando tu partida…");
    await this.elegirPartida(avisa);
    avisa("Abriendo el emulador…");
    const [{ default: DS }] = await Promise.all([import("./emu/ds.js"), this.altavoz()]);
    const M = this.M = await DS({ print() {}, printErr() {} });
    const p = M._memoria_rom(ficha.tam);
    await cargarRom(this.clave, ficha, (t, a) => { M.HEAPU8.set(t, p + a); avisa(`Cargando el juego… ${Math.round((a + t.length) / ficha.tam * 100)} %`); });
    const sav = await leer("sav/" + this.clave), s = M._memoria_sav();
    M.HEAPU8.fill(255, s, s + SAV);
    if (sav) M.HEAPU8.set(new Uint8Array(sav), s);
    if (M._arrancar(this.audio?.sampleRate || 48000)) throw Error("El emulador no ha podido abrir el juego.");
    this.curva = curvas(M.HEAPU8.subarray(p, p + ficha.tam));
    this.mts = ensenan(M.HEAPU8.subarray(p, p + ficha.tam));
    await this.volverAlPunto();
    await this.envio.abrir();
    this.corte = new AbortController();
    const o = { signal: this.corte.signal };
    document.addEventListener("visibilitychange", () => { if (document.hidden) this.apartar(); }, o);
    addEventListener("pagehide", () => this.apartar(), o);
    // Si no se ha entrado con una pulsación (se viene de la web), el sonido arranca con la primera tecla o toque
    for (const t of ["pointerup", "touchend", "keydown"]) addEventListener(t, () => { if (this.marcha && this.audio && this.audio.state !== "running") this.audio.resume().catch(() => {}); }, { ...o, capture: true, passive: true });
    this.listo = true; this.tPunto = this.tSubida = performance.now();
    if (this.nube.local.sucio) this.subirTodo();
    this.seguir();
    this.emision.ciclo();
  }

  // --- partida sincronizada ---
  /** Deja en el dispositivo la partida con la que se va a jugar. */
  async elegirPartida(avisa) {
    const k = this.clave, [sav, punto] = [await leer("sav/" + k), await leer("punto/" + k)];
    const hay = !!(sav || punto), r = await this.nube.abrir(hay), d = decidir(r.local, r), P = Object.values(r.partidas);
    this.envio.turno = r.turno;
    if (r.local.elegida) { await this.nube.apunta({ base: r.version, sucio: true, elegida: false }); return; }      // la ha recuperado a mano
    let s = null;
    if (d.que === "conflicto") {
      s = r.partidas.sav ? await this.nube.baja("sav") : null;
      const aqui = leerPartida(sav && new Uint8Array(sav)), alli = { id: leerPartida(s).id, tiempo: Math.max(...P.map(x => x.tiempo || 0)), t: Math.max(...P.map(x => x.momento)) * 1000 };
      if (ganaLocal({ id: aqui.id, tiempo: Math.max(aqui.tiempo || 0, punto?.tiempo || 0), nunca: !r.local.base, t: r.local.t || 0 }, alli)) {
        if (s && alli.id !== aqui.id) await poner("previa/" + k, { sav: s.buffer, t: alli.t, tiempo: alli.tiempo });
        await this.nube.apunta({ base: r.version, sucio: true });
        return;
      }
    } else if (d.que === "local") return;
    avisa("Descargando tu partida…");
    s ||= r.partidas.sav ? await this.nube.baja("sav") : null;
    if (hay && (d.que === "conflicto" || leerPartida(s).id !== leerPartida(sav && new Uint8Array(sav)).id))      // la que había aquí se puede recuperar
      await poner("previa/" + k, { sav, punto, t: r.local.t, tiempo: r.local.tiempo });
    let p = d.punto ? desempaquetar(await this.nube.baja("web")) : null;
    if (p && (!this.valen.includes(p.sha) || p.version !== VERSION)) p = null;
    await (s ? poner("sav/" + k, s.buffer) : borrar("sav/" + k));
    await (p ? poner("punto/" + k, { ...p, gz: true, intentos: 0 }) : borrar("punto/" + k));
    await this.nube.apunta({ base: r.version, sucio: false });
  }

  async subirTodo() {
    const [s, p] = [await leer("sav/" + this.clave), await leer("punto/" + this.clave)];
    if (s) await this.nube.pon("sav", new Uint8Array(s), this.nube.local.tiempo);
    if (p) await this.nube.pon("web", empaquetar({ ...p, gz: true, datos: p.gz ? p.datos : await gzip(p.datos) }), p.tiempo);
    return this.nube.subir();
  }

  async altavoz() {
    if (!this.audio) return;
    try {
      await this.audio.audioWorklet.addModule(new URL("./sonido.js", import.meta.url));
      this.cola = new AudioWorkletNode(this.audio, "sonido", { numberOfInputs: 0, outputChannelCount: [2] });
      this.cola.port.onmessage = e => { this.nivel = e.data; };
      this.volumen_ = this.audio.createGain(); this.volumen();
      this.cola.connect(this.volumen_).connect(this.audio.destination);
    } catch { this.cola = null; }                     // sin sonido se puede jugar igual
  }

  // --- autoguardado: seguir donde estaba aunque se cierre sin guardar ---
  async volverAlPunto() {
    const k = "punto/" + this.clave, x = await leer(k), M = this.M;
    if (!x) return;
    if (!this.valen.includes(x.sha) || x.version !== VERSION || x.intentos >= 2) return borrar(k);
    await poner(k, { ...x, intentos: x.intentos + 1 });     // si al cargarlo se cierra la app, que no se repita sin fin
    const datos = x.gz ? await gunzip(x.datos) : x.datos, p = M._estado_memoria(datos.length);
    M.HEAPU8.set(datos, p);
    if (!M._estado_cargar()) { await borrar(k); location.reload(); return new Promise(() => {}); }
    this.memoria = x.memoria;
    this.M._sav_cambiado();                           // el punto lleva dentro su partida: no es el juego guardando
    await poner("sav/" + this.clave, this.sav().buffer);
    setTimeout(() => { if (!this.roto) leer(k).then(y => y && y.t === x.t && poner(k, { ...y, intentos: 0 })); }, 5000);
  }

  /** Guarda el punto exacto. Con prisa (la app se va), primero sin comprimir, que es inmediato. */
  async guardarPunto(prisa) {
    const M = this.M, n = M._estado_guardar();
    if (!n) return;
    const p = M._estado_memoria(0), datos = M.HEAPU8.slice(p, p + n), k = "punto/" + this.clave, t = this.tUltimo = Date.now(), tiempo = this.tiempo ?? this.nube.local.tiempo;
    const ficha = { sha: this.sha, version: VERSION, intentos: 0, t, tiempo, memoria: this.vigilante?.memoria() || this.memoria };
    this.tPunto = performance.now();
    if (prisa) await poner(k, { ...ficha, gz: false, datos });
    const z = await (prisa ? gzip : gzipAparte)(datos);
    if (this.tUltimo !== t) return;                   // ya hay otro más nuevo
    await poner(k, { ...ficha, gz: true, datos: z });
    await this.nube.pon("web", empaquetar({ ...ficha, gz: true, datos: z }), tiempo);
  }

  /** El autoguardado de cada minuto. Al servidor va cada pocos minutos, o enseguida si el juego ha guardado. */
  async autoguardar(ya) {
    if (this.guardando) return;
    this.guardando = true;
    try {
      await this.guardarPunto();
      if (ya || performance.now() - this.tSubida > CADA_SUBIDA) { this.tSubida = performance.now(); await this.nube.subir(); }
    } catch (e) { this.avisa("mal", "No se ha podido guardar en este dispositivo: " + e.message); }
    finally { this.guardando = false; }
  }

  // --- partida guardada ---
  sav() { const p = this.M._memoria_sav(); return this.M.HEAPU8.slice(p, p + SAV); }

  /** El juego escribe a trozos: se guarda cuando lleva medio segundo quieto, o ya mismo si hay prisa. */
  async mirarSav(prisa) {
    if (this.M._sav_cambiado()) { this.savPorGuardar = true; if (!prisa) return; }
    if (!this.savPorGuardar) return;
    this.savPorGuardar = false;
    const s = this.sav();
    try {
      if (!prisa) await borrar("punto/" + this.clave);   // si se cierra justo ahora, que no vuelva a antes de guardar
      await poner("sav/" + this.clave, s.slice().buffer);
      await this.nube.pon("sav", s, this.tiempo ?? this.nube.local.tiempo);
      if (!prisa) { this.guardando = false; await this.autoguardar(true); }
    } catch (e) { this.avisa("mal", "No se ha podido guardar en este dispositivo: " + e.message); }
  }

  // --- marcha ---
  seguir() {
    if (this.marcha || !this.listo || this.roto) return;
    this.marcha = true; this.antes = performance.now(); this.debe = 0; this.nivel = 1; this.n ||= 0; this.medida = [this.antes, this.n];
    this.audio?.resume().catch(() => {});
    navigator.wakeLock?.request("screen").then(w => { if (this.marcha) this.despierto = w; else w.release(); }, () => {});
    this.rueda = requestAnimationFrame(() => this.vuelta());
  }

  /** ×1 → ×2 → ×3 → ×1 */
  acelerar() {
    if (!this.marcha) return;
    this.veces = this.veces % 3 + 1; this.debe = 0; this.sobra = 0;
    this.medida = [performance.now(), this.n]; this.velocidad = 100 * this.veces;
    this.alAcelerar(this.veces);
  }

  /** Para saber, si alguien dice que no le acelera, si es que no da más de sí o que la velocidad se ha quitado. */
  rinde(corto) {
    const ms = this.cuesta.toLocaleString("es-ES", { maximumFractionDigits: 1 });
    return `Velocidad: ×${this.veces}, va al ${this.velocidad} %` + (this.cuesta ? ` (${ms} ms por imagen)` : "") + (!corto && this.veces > 1 && this.velocidad < 85 * this.veces ? ". El dispositivo no da para más: prueba a quitar el ahorro de batería o a ponerlo en modo rendimiento." : "");
  }

  parar() {
    if (!this.marcha) return;
    this.marcha = false;
    cancelAnimationFrame(this.rueda);
    this.mandos.soltar();
    this.cola?.port.postMessage(null);
    this.despierto?.release().catch(() => {}); this.despierto = null;
  }

  /** La app deja de verse: iOS puede cerrarla en cualquier momento, así que se guarda todo ahora. */
  apartar() {
    if (!this.marcha && !this.sucio) return;          // en pausa y ya guardado
    if (this.marcha) { this.parar(); this.para(); }
    this.audio?.suspend().catch(() => {});
    this.conservar().then(() => this.nube.subir());
    this.envio.mandar(true).catch(() => {});
  }

  conservar() {
    if (this.roto) return Promise.resolve();
    this.sucio = false;
    try { return Promise.all([this.mirarSav(true), this.guardarPunto(true), this.envio.guardar()]).catch(() => {}); }
    catch (e) { this.romper(e); return Promise.resolve(); }
  }

  async salir() {
    this.emision.fin = true;
    this.parar();
    await this.conservar();
    await Promise.race([Promise.all([this.envio.acabar(), this.nube.subir()]), new Promise(si => setTimeout(si, 15000))]);
  }

  romper(e) {
    console.error(e);
    this.roto = true; this.parar();
    this.avisa("roto", "El emulador se ha parado. Vuelve a abrir el juego: seguirás desde el último autoguardado.");
  }

  vuelta() {
    if (!this.marcha) return;
    this.rueda = requestAnimationFrame(() => this.vuelta());
    this.tVuelta = performance.now();
    this.avanza();
  }

  /** Otra tanda sin esperar a la pantalla. Esperando se pierde tiempo, y Android cree que sobra procesador y lo frena o lo deja en los núcleos lentos. */
  encadena() {
    if (!this.canal) { this.canal = new MessageChannel(); this.canal.port1.onmessage = () => { this.encadenada = false; if (this.marcha) this.avanza(); }; }
    if (this.encadenada || performance.now() - this.tVuelta > 100) return;      // que la pantalla también tenga su turno
    this.encadenada = true;
    this.canal.port2.postMessage(0);
  }

  avanza() {
    const ahora = performance.now();
    // El sonido manda: si la cola se vacía se corre un pelín más, y si se llena, menos
    const ajuste = this.veces === 1 && this.audio?.state === "running" && this.cola ? Math.max(-.01, Math.min(.01, (this.nivel - 1) * .02)) : 0, paso = PASO * (1 + ajuste);
    this.debe += Math.min(ahora - this.antes, 250) * this.veces; this.antes = ahora;
    let n = Math.floor(this.debe / paso);
    if (!n) return;
    this.debe -= n * paso;
    if (n > 4 * this.veces) { n = 4 * this.veces; this.debe = 0; }     // si el teléfono no llega, se ralentiza en vez de ahogarse
    const n0 = this.n;
    try {
      while (n--) {
        // Acelerando se saltan imágenes para llegar a la velocidad pedida: unas 30 por segundo, o menos si el móvil no da para más
        const t = performance.now(), justo = this.veces > 1 && t - ahora + 2 * this.cuesta > Math.min(TOPE[1], Math.max(TOPE[0], 5 * this.cuesta));
        this.cuadro(!n || justo);
        this.cuesta += (performance.now() - t - this.cuesta) * .05;
        if (justo) { if (n) this.debe = 0; break; }
      }
    } catch (e) { return this.romper(e); }
    if (this.marcha && performance.now() - ahora > (this.n - n0) * PASO / this.veces) this.encadena();       // no llega
    if (ahora - this.medida[0] > 1000) { this.velocidad = Math.round((this.n - this.medida[1]) / (ahora - this.medida[0]) * PASO * 100); this.medida = [ahora, this.n]; }
  }

  cuadro(dibujar) {
    const M = this.M;
    this.sucio = true;
    M._cuadro(dibujar ? 1 : 0, ...this.mandos.leer());
    const k = M._muestras();
    if (k && this.cola && this.audio.state === "running") {
      const s = this.sonido(new Int16Array(M.HEAPU8.buffer, M._memoria_sonido(), k * 2));
      this.cola.port.postMessage(s, [s.buffer]);
    }
    if (dibujar) {
      const p = M._memoria_pantalla(), t = 256 * 192 * 4;
      this.lienzos.forEach((c, i) => { this.imagenes[i].data.set(M.HEAPU8.subarray(p + i * t, p + (i + 1) * t)); c.putImageData(this.imagenes[i], 0, 0); });
    }
    if (++this.n % 3 === 0) this.vigilar();
    if (this.n % 30 === 0) { this.mirarSav(); if (performance.now() - this.tPunto > CADA_PUNTO) this.autoguardar(); }
  }

  /** Pone el volumen elegido. Al cuadrado: el oído nota así la barra más pareja. */
  volumen() { this.volumen_?.gain.setTargetAtTime((ajustes.volumen / 100) ** 2, this.audio.currentTime, .02); }

  /** Acelerando sobran muestras: se cogen salteadas, según la velocidad real, para que el sonido no se corte ni se retrase. */
  sonido(s) {
    if (this.veces === 1) return s.slice();
    const paso = Math.max(1, this.velocidad / 100 * (1 + Math.max(-.1, Math.min(.1, (this.nivel - 1) * .1)))), k = s.length / 2, r = new Int16Array(2 * Math.ceil(k / paso) + 2);
    let i = this.sobra || 0, n = 0;
    for (; i < k; i += paso) { const j = Math.floor(i) * 2; r[n++] = s[j]; r[n++] = s[j + 1]; }
    this.sobra = i - k;
    return r.slice(0, n);
  }

  /** Lo que contesta el servidor a cada envío: si falta el Pokémon de esta ruta, si el que ha salido es el que cuenta y qué objetos hay que dar. */
  oye(r, tarde) {
    const { estado } = this.envio;
    if (!tarde && r.dar) {
      this.dar = r.dar;
      this.caramelos = r.caramelos || 0;
      if (r.prestada !== this.prestada) { this.prestada = r.prestada; this.tenia = 1; this.menos = 0; }
    }
    if (!r.devolver) this.devuelto = false;              // las respuestas que ya venían de camino aún lo piden
    this.devolver = !!r.devolver && !this.devuelto;
    if (r.lugar && r.lugar !== this.lugar) { this.lugar = r.lugar; this.recordado = false; }
    if (r.encuentro?.evento) this.recuerda("evento", r.encuentro);
    else if (r.encuentro) {
      this.recordado = !r.encuentro.tenia;            // tras saltarse un repetido se recuerda que aún falta el de la ruta
      this.recuerda(r.encuentro.tenia ? "repetido" : "primero", r.encuentro);
    }
    else if (r.falta && !this.recordado && !estado.en_combate && this.partida && (r.falta.hierba || pesca(this.partida))) {
      this.recordado = true;
      this.recuerda("ruta", { lugar: r.lugar, ...r.falta });
    }
  }

  /** Pone en la mochila lo que diga el servidor, solo mientras el jugador da un paso. */
  regalar(estado, sucesos) {
    if (!this.dar.length && !this.caramelos && !this.devolver && !descolocados(this.partida) || estado.en_combate) { this.sitio = null; return; }
    const antes = this.sitio, p = this.partida;
    this.sitio = sitio(p);
    if (!anda(antes, this.sitio)) return;
    const estaba = this.devolver ? devolver(p, estado.mapa) : null;
    if (estaba !== null) {
      this.devolver = false; this.devuelto = true; this.tPunto = -Infinity;
      sucesos.push({ tipo: "devuelto", mapa: estado.mapa, estaba });
      this.recuerda("devuelto", { estaba });
    }
    const movidos = recolocar(p), puestos = [];
    if (movidos) { this.recuerda("movidos", { cuantos: movidos }); this.tPunto = -Infinity; }
    for (const que of this.dar) {
      const x = que === "repartir" ? { objeto: REPARTIR, prestada: false } : this.mts && elegir(p, this.mts, this.llevan(estado));
      if (!x || (que === "repartir" && cuantos(p, REPARTIR)) || !meter(p, x.objeto)) continue;
      if (x.prestada) { this.prestada = x.objeto; this.tenia = 1; ajustar(p, this.mts, x.objeto); }
      puestos.push(x);
    }
    if (this.caramelos && meter(p, CARAMELO, this.caramelos)) puestos.push({ objeto: CARAMELO, prestada: false, cuantos: this.caramelos });
    this.dar = []; this.caramelos = 0;
    if (!puestos.length) return;
    sucesos.push(...puestos.map(x => ({ tipo: "regalo", mapa: estado.mapa, tiempo: estado.tiempo, ...x })));
    this.recuerda("regalo", { objetos: puestos });
    this.tPunto = -Infinity;                          // autoguardado ya: que no los pierda si cierra enseguida
  }

  llevan(estado) { return [...estado.equipo, ...(this.partida.cajas() || []).flatMap(c => c.mons)].map(m => m.objeto); }

  /** La MT prestada enseña Destello hasta que se gasta. Entonces ese número vuelve al ataque de su ROM. */
  prestar(estado, sucesos) {
    if (!this.mts || this.prestada === undefined) return;         // hasta que el servidor no diga cuál es, no se toca
    if (this.prestada) {
      const n = cuantos(this.partida, this.prestada) + this.llevan(estado).filter(x => x === this.prestada).length;
      if (n >= this.tenia) { this.tenia = n; this.menos = 0; }
      else if (++this.menos > 60 || estado.equipo.some(m => m.movs.includes(DESTELLO))) {      // o ya lo sabe alguien, o faltan tres segundos: no es que la esté pasando al PC
        sucesos.push({ tipo: "gastada", mapa: estado.mapa, objeto: this.prestada, tiempo: estado.tiempo });
        this.prestada = null;
      }
    }
    ajustar(this.partida, this.mts, this.prestada);
  }

  vigilar() {
    const ram = () => new Uint8Array(this.M.HEAPU8.buffer, this.M._memoria_ram(), TAM);
    try {
      if (!this.partida?.viva()) {
        if (this.n % 60) return;
        this.partida = null;
        this.partida = new Partida(ram, this.curva);
        this.partida.cada = 5;                        // un cuarto de segundo
        this.vigilante = new Vigilante(this.partida, this.memoria);
        this.casino = new Casino();
        this.sitio = null; this.memoria = undefined; this.envio.seguido = false; this.tCajas = -Infinity;
      }
      if (this.n % 15 === 0) this.casino.mirar(this.partida);      // el tablero nace mucho antes de que se vean las pistas
      const [estado, sucesos] = this.vigilante.mirar();
      if (!estado) return;
      this.tiempo = estado.tiempo;
      this.prestar(estado, sucesos);
      this.regalar(estado, sucesos);
      let cajas = null;
      if (this.n - this.tCajas > 120) { cajas = this.partida.cajas(); this.tCajas = this.n; }
      this.envio.apunta(estado, sucesos, cajas);
    } catch (e) { if (!(e instanceof Cerrado)) throw e; }
  }
}

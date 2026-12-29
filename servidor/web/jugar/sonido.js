// Cola de sonido entre el emulador y el altavoz.
registerProcessor("sonido", class extends AudioWorkletProcessor {
  constructor() {
    super();
    this.n = 16384; this.b = new Float32Array(this.n * 2);
    this.lee = this.hay = this.cuenta = 0; this.suena = false;
    this.meta = Math.round(sampleRate * .06);
    this.port.onmessage = ({ data }) => {
      if (!data) { this.hay = 0; this.suena = false; return; }
      const k = data.length / 2;
      if (this.hay + k > this.n) { const sobra = this.hay - this.meta; this.lee = (this.lee + sobra) % this.n; this.hay = this.meta; }
      for (let i = 0; i < k; i++) {
        const p = (this.lee + this.hay + i) % this.n * 2;
        this.b[p] = data[i * 2] / 32768; this.b[p + 1] = data[i * 2 + 1] / 32768;
      }
      this.hay += k;
    };
  }
  process(_, [[izq, der = izq]]) {
    if (!this.suena && this.hay >= this.meta) this.suena = true;
    if (this.suena && this.hay < izq.length) this.suena = false;
    if (this.suena) {
      for (let i = 0; i < izq.length; i++) {
        const p = (this.lee + i) % this.n * 2;
        izq[i] = this.b[p]; der[i] = this.b[p + 1];
      }
      this.lee = (this.lee + izq.length) % this.n; this.hay -= izq.length;
    }
    if (++this.cuenta % 16 === 0) this.port.postMessage(this.suena ? this.hay / this.meta : 1);
    return true;
  }
});

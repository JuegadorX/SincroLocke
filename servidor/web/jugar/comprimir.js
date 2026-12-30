// Comprime la pantalla en un hilo aparte: en el principal, Chrome lo aplaza si el juego no le deja un hueco.
const lienzo = new OffscreenCanvas(256, 384), pinta = lienzo.getContext("2d", { alpha: false, willReadFrequently: true });

onmessage = async ({ data }) => {
  try {
    data.forEach((x, i) => pinta.putImageData(new ImageData(x, 256, 192), 0, 192 * i));
    const b = await (await lienzo.convertToBlob({ type: "image/jpeg", quality: .8 })).arrayBuffer();
    postMessage(b, [b]);
  } catch { postMessage(null); }
};

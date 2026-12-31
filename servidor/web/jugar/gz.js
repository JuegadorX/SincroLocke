// Comprime los autoguardados en un hilo aparte: en el del juego son décimas de segundo parado cada minuto.
onmessage = async ({ data: [d, puerto] }) => {
  try {
    const z = await new Response(new Blob([d]).stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer();
    puerto.postMessage(z, [z]);
  } catch { puerto.postMessage(null); }
};

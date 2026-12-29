// Puente entre DeSmuME y jugar en el navegador de Sincrolocke. Se compila dentro de desmume-wasm.
// Copyright (c) 2026 Jx. Basado en desmume/wasm-port/main.cpp de https://github.com/44670/desmume-wasm
// Licencia: GPL-2.0-or-later, como DeSmuME (ver COPYING).
//
// A propósito no hay trucos ni estados que el jugador pueda guardar y cargar: el único estado es el que
// hace la página cada minuto y al pasar a segundo plano, para seguir en el mismo punto si se cierra.
#include <emscripten.h>
#include <stdarg.h>
#include <time.h>
#include <string.h>

#include "types.h"
#include "common.h"
#include "MMU.h"
#include "NDSSystem.h"
#include "GPU.h"
#include "SPU.h"
#include "emufile.h"
#include "rasterize.h"
#include "render3D.h"
#include "saves.h"
#include "mic.h"
#include "utils/colorspacehandler/colorspacehandler.h"

// Lo que el resto del emulador espera encontrar aquí
int DESMUME_SAMPLE_RATE = 48000;
extern double samples_per_hline;
EMUFILE_MEMORY *savFile = new EMUFILE_MEMORY();
u8 *romBuffer = NULL;
int romLen = 0;
volatile bool execute = true;
volatile bool paused = false;
int emuLastError = 0;

// Sin micrófono: el juego no lo necesita
BOOL Mic_Init() { return TRUE; }
void Mic_Reset() {}
void Mic_DeInit() {}
u8 Mic_ReadSample() { return 64; }
void mic_savestate(EMUFILE &) {}
bool mic_loadstate(EMUFILE &, int) { return true; }

// Este port no descifra nada: solo acepta copias cuya zona segura ya está legible, como las que se sacan de un cartucho
bool DecryptSecureArea(u8 *, u8 *segura) { return ((u32 *)segura)[0] == 0xE7FFDEFF && ((u32 *)segura)[1] == 0xE7FFDEFF; }

static void aviso(const char *f, ...) { va_list a; va_start(a, f); vprintf(f, a); va_end(a); printf("\n"); }
static bool pregunta(const char *, ...) { return false; }
static msgBoxInterface Mensajes = {aviso, pregunta, aviso, aviso};

// --- sonido: cada cuadro deja aquí sus muestras y la app las recoge ---
static const u32 MAX_SONIDO = 8192;
static s16 sonido_buf[MAX_SONIDO * 2];
static u32 sonido_n = 0;
static int snd_init(int) { return 0; }
static void nada() {}
static void snd_mezcla(s16 *, u32) {}
static u32 snd_hueco() { return 0; }
static void snd_volumen(int) {}
static void snd_recoge(s16 *b, size_t n, ESynchMode, ISynchronizingAudioBuffer *) {
  if (sonido_n + n > MAX_SONIDO) return;
  memcpy(sonido_buf + sonido_n * 2, b, n * 4);
  sonido_n += n;
}
static SoundInterface_struct Sonido = {1, "Sincrolocke", snd_init, nada, snd_mezcla, snd_hueco, nada, nada, snd_volumen, nada, snd_recoge, NULL};
SoundInterface_struct *SNDCoreList[] = {&SNDDummy, &Sonido, NULL};
GPU3DInterface *core3DList[] = {&gpu3DNull, &gpu3DRasterize, NULL};

// --- partida guardada: 512 KB en crudo, igual que el .sav de melonDS ---
static const u32 SAV = 512 * 1024;
static u8 sav_buf[SAV];
static const char PIE[] = "|<--Snip above here to create a raw sav by excluding this DeSmuME savedata footer:";
static const char GALLETA[] = "|-DESMUME SAVE-|";

static EMUFILE_MEMORY *estado = NULL;
static u32 pantalla[256 * 192 * 2];

extern "C" {

unsigned cpu_features_get_core_amount(void) { return 1; }

EMSCRIPTEN_KEEPALIVE u8 *memoria_rom(int n) { return romBuffer = (u8 *)malloc(romLen = n); }
EMSCRIPTEN_KEEPALIVE u8 *memoria_sav() { return sav_buf; }
EMSCRIPTEN_KEEPALIVE u8 *memoria_ram() { return MMU.MAIN_MEM; }
EMSCRIPTEN_KEEPALIVE u32 *memoria_pantalla() { return pantalla; }
EMSCRIPTEN_KEEPALIVE s16 *memoria_sonido() { return sonido_buf; }
EMSCRIPTEN_KEEPALIVE int muestras() { int n = sonido_n; sonido_n = 0; return n; }

// La ROM ya tiene que estar en memoria_rom() y la partida en memoria_sav() (todo 0xFF si es nueva)
EMSCRIPTEN_KEEPALIVE int arrancar(int frecuencia) {
  srand(time(NULL));
  DESMUME_SAMPLE_RATE = frecuencia;
  samples_per_hline = (frecuencia / 59.8261) / 263.0;
  const u32 campos[] = {SAV, SAV, 6 /* FLASH 4 Mbit */, 3, SAV, 0};
  savFile->fwrite(sav_buf, SAV);
  savFile->fwrite(PIE, sizeof(PIE) - 1);
  savFile->fwrite(campos, sizeof(campos));
  savFile->fwrite(GALLETA, sizeof(GALLETA) - 1);
  CommonSettings.fwConfig.language = 5;                     // español
  msgbox = &Mensajes;
  if (NDS_Init()) return 1;
  SPU_ChangeSoundCore(1, 4096);
  GPU->Change3DRendererByID(RENDERID_SOFTRASTERIZER);
  if (NDS_LoadROM("rom.nds") <= 0) return 2;
  SPU_SetSynchMode(ESynchMode_Synchronous, ESynchMethod_N);
  SPU_SetVolume(100);
  savFile->changed = false;
  return 0;
}

// Teclas, del bit 0 al 11: A B Select Start Derecha Izquierda Arriba Abajo R L X Y (como los registros de la DS)
EMSCRIPTEN_KEEPALIVE void cuadro(int dibujar, u32 t, int toca, int x, int y) {
  if (!dibujar) NDS_SkipNextFrame();
  if (toca) NDS_setTouchPos(x, y); else NDS_releaseTouch();
#define T(n) ((t >> n & 1) != 0)
  NDS_setPad(T(4), T(5), T(7), T(6), T(2), T(3), T(1), T(0), T(11), T(10), T(9), T(8), false, false);
  NDS_beginProcessingInput();
  NDS_endProcessingInput();
  NDS_exec<false>();
  if (dibujar)
    ColorspaceConvertBuffer555To8888Opaque<false, false>((const u16 *)GPU->GetDisplayInfo().masterNativeBuffer, pantalla, 256 * 192 * 2);
}

// 1 si el juego ha escrito en la partida desde la última vez. La copia queda en memoria_sav()
EMSCRIPTEN_KEEPALIVE int sav_cambiado() {
  if (!savFile->changed) return 0;
  savFile->changed = false;
  memcpy(sav_buf, savFile->buf(), SAV);
  return 1;
}

EMSCRIPTEN_KEEPALIVE int estado_guardar() {
  delete estado;
  estado = new EMUFILE_MEMORY();
  return savestate_save(*estado, 0) ? estado->size() : 0;
}
EMSCRIPTEN_KEEPALIVE u8 *estado_memoria(int n) {            // n > 0: sitio para cargar uno
  if (n > 0) { delete estado; estado = new EMUFILE_MEMORY(n); }
  return estado->buf();
}
EMSCRIPTEN_KEEPALIVE int estado_cargar() {
  estado->fseek(0, SEEK_SET);
  bool bien = savestate_load(*estado);
  delete estado;
  estado = NULL;
  return bien;
}
}

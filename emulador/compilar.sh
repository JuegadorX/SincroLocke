#!/usr/bin/env bash
# Compila DeSmuME para jugar en el navegador. Necesita git y Emscripten (emcc) en el PATH.
#   emulador/compilar.sh [carpeta de trabajo]
set -euo pipefail
aqui="$(cd "$(dirname "$0")" && pwd)"
obra="${1:-$aqui/obra}"
commit=1015846aa90741d22bd0e93286a7921e607685c2
[[ -d "$obra/desmume-wasm" ]] || git clone -q https://github.com/44670/desmume-wasm "$obra/desmume-wasm"
git -C "$obra/desmume-wasm" checkout -q -f "$commit"
git -C "$obra/desmume-wasm" apply "$aqui/arreglos.patch"
src="$obra/desmume-wasm/desmume/src"
mkdir -p "$obra/o"

fuentes="armcpu arm_instructions bios cp15 common debug Database emufile encrypt FIFO firmware GPU mc path readwrite wifi
MMU NDSSystem ROMReader render3D rtc saves slot1 slot2 SPU matrix gfx3d thumb_instructions movie cheatSystem texcache rasterize version
driver metaspu/metaspu utils/advanscene utils/datetime utils/guid utils/emufat utils/fsnitro utils/xstring utils/vfat utils/dlditool
utils/decrypt/crc utils/decrypt/decrypt utils/decrypt/header utils/colorspacehandler/colorspacehandler
utils/tinyxml/tinystr utils/tinyxml/tinyxml utils/tinyxml/tinyxmlerror utils/tinyxml/tinyxmlparser
utils/libfat/cache utils/libfat/directory utils/libfat/disc utils/libfat/fatdir utils/libfat/fatfile utils/libfat/filetime
utils/libfat/file_allocation_table utils/libfat/libfat utils/libfat/libfat_public_api utils/libfat/lock utils/libfat/partition
addons/slot2_auto addons/slot2_mpcf addons/slot2_paddle addons/slot2_gbagame addons/slot2_none addons/slot2_rumblepak addons/slot2_guitarGrip
addons/slot2_expMemory addons/slot2_piano addons/slot2_passme addons/slot1_none addons/slot1_r4 addons/slot1_retail_nand addons/slot1_retail_auto
addons/slot1_retail_mcrom addons/slot1_retail_mcrom_debug addons/slot1comp_mc addons/slot1comp_rom addons/slot1comp_protocol
filter/videofilter filter/xbrz filter/deposterize"
sin="-ffile-prefix-map=$src=desmume"                 # que no queden en el binario las rutas de quien compila
opc="$sin -O3 -flto -msimd128 -std=gnu++14 -DHAVE_LIBZ -DNDEBUG -DPACKAGE_VERSION=\"\" -sUSE_ZLIB=1 -w -I$src -I$src/libretro-common/include"
cc() { [[ "$obra/o/$2.o" -nt "$src/$1.c" ]] || emcc $sin -O3 -flto -w -I"$src/libretro-common/include" -c "$src/$1.c" -o "$obra/o/$2.o"; }
compila() { for f in "$@"; do o="$obra/o/${f//\//_}.o"; [[ "$o" -nt "$src/$f.cpp" ]] || em++ $opc -c "$src/$f.cpp" -o "$o" || { echo "FALLA $f" >&2; exit 1; }; done; }
export -f compila; export opc src obra
echo $fuentes | tr ' ' '\n' | xargs -P "${HILOS:-6}" -n 1 bash -c 'compila "$0"'
cc libretro-common/encodings/encoding_utf utf
em++ $opc -c "$aqui/puente.cpp" -o "$obra/o/puente.o"
em++ -O3 -flto -msimd128 -sUSE_ZLIB=1 $(for f in $fuentes; do echo "$obra/o/${f//\//_}.o"; done) "$obra/o/puente.o" "$obra/o/utf.o" -o "$aqui/../servidor/web/jugar/emu/ds.js" --no-entry \
  -sMODULARIZE -sEXPORT_ES6 -sENVIRONMENT=web,worker,node -sDYNAMIC_EXECUTION=0 -sALLOW_MEMORY_GROWTH -sINITIAL_MEMORY=335544320 -sMAXIMUM_MEMORY=1073741824 \
  -sSTACK_SIZE=1048576 -sMALLOC=emmalloc -sEXPORTED_RUNTIME_METHODS=HEAPU8 -sEXPORT_NAME=DS \
  -sBINARYEN_EXTRA_PASSES=--one-caller-inline-max-function-size=1      # sin juntarlo todo en una función enorme, que los móviles optimizan peor
cp "$obra/desmume-wasm/desmume/COPYING" "$aqui/../servidor/web/jugar/emu/COPYING"
ls -l "$aqui/../servidor/web/jugar/emu"

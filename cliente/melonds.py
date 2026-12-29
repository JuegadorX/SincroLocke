"""Pide a melonDS que guarde o cargue su estado 8, con la misma tecla que usaría el jugador (Mayús+F8 y F8). No le quita el foco."""
import ctypes as C, os, time, tomllib
from ctypes import wintypes as W

F8, MAYUS = 0x77, (0x10, 0xA0)


def ajustes(melonds):
    """La configuración de melonDS: junto al exe o, si no es portátil, en la carpeta del usuario."""
    for c in (os.path.dirname(melonds), os.path.join(os.environ.get("APPDATA", "."), "melonDS")):
        try:
            with open(os.path.join(c, "melonDS.toml"), "rb") as f:
                return tomllib.load(f)
        except (OSError, ValueError):
            pass
    return {}


def carpetas(melonds):
    """(partida, estado): si melonDS los deja junto a la ROM, que es lo normal y lo que se puede sincronizar."""
    a = ajustes(melonds)
    suyos = [d for d in (a, *(x for k, x in a.items() if k.startswith("Instance") and isinstance(x, dict)))]
    vacio = lambda k: not any(d.get(k) for d in suyos)
    return vacio("SaveFilePath"), vacio("SaveFilePath") and vacio("SavestatePath") and not (a.get("Savestate") or {}).get("RelocSRAM")


def _ventana(pid):
    u, mejor = C.windll.user32, (0, None, None)

    @C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def mirar(h, _):
        nonlocal mejor
        p, r = W.DWORD(), W.RECT()
        hilo = u.GetWindowThreadProcessId(W.HWND(h), C.byref(p))
        if p.value == pid and u.IsWindowVisible(W.HWND(h)):
            u.GetWindowRect(W.HWND(h), C.byref(r))
            mejor = max(mejor, ((r.right - r.left) * (r.bottom - r.top), h, hilo))
        return True
    u.EnumWindows(mirar, 0)
    return mejor[1:]


def estado(pid, guardar):
    """Pulsa la tecla del estado 8. Quien llama comprueba si ha hecho efecto."""
    u, (h, hilo) = C.WinDLL("user32"), _ventana(pid)
    if not h:
        return False
    enviar = u.SendMessageTimeoutW
    enviar.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, C.POINTER(C.c_size_t)]
    enviar.restype = W.LPARAM
    r, mio, tecla = C.c_size_t(), C.windll.kernel32.GetCurrentThreadId(), 1 | u.MapVirtualKeyW(F8, 0) << 16
    u.GetForegroundWindow.restype = u.SetFocus.restype = W.HWND
    if not u.AttachThreadInput(mio, hilo, True):
        return False
    detras = u.GetForegroundWindow() != h
    try:
        if detras:                              # si juega con otra ventana delante: foco solo dentro de melonDS, sin sacarlo al frente
            u.SetFocus(W.HWND(h))
            time.sleep(.05)
        antes = (C.c_ubyte * 256)()
        u.GetKeyboardState(antes)
        ahora = (C.c_ubyte * 256)(*antes)
        for k in (*MAYUS, 0xA1, 0x11, 0xA2, 0xA3, 0x12, 0xA4, 0xA5):      # solo Mayús, y solo para guardar
            ahora[k] = 0x80 if guardar and k in MAYUS else 0
        u.SetKeyboardState(ahora)
        bien = enviar(h, 0x100, F8, tecla, 2, 1000, C.byref(r))
        u.SetKeyboardState(antes)
        enviar(h, 0x101, F8, tecla | 0xC0000000, 2, 1000, C.byref(r))
        return bool(bien)
    finally:
        if detras:
            u.SetFocus(None)
        u.AttachThreadInput(mio, hilo, False)

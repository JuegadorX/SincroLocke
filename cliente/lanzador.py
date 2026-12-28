"""Ventana del lanzador."""
import ctypes, os, queue, threading, tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .nucleo import Sesion, cargar_ajustes, guardar_ajustes, preparar_rom
from .parche import ParcheMalo
from .red import Rechazado, Servidor, SinRed


class Ventana(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Sincrolocke")
        self.minsize(460, 0)
        self.resizable(True, False)
        self.a, self.cola, self.jugando = cargar_ajustes(), queue.Queue(), False
        self.v = {k: tk.StringVar(value=self.a.get(k, "")) for k in ("servidor", "usuario", "melonds", "original")}
        self.v["clave"], self.texto = tk.StringVar(), tk.StringVar()
        self.marco = ttk.Frame(self, padding=16)
        self.marco.pack(fill="both", expand=True)
        self.marco.columnconfigure(1, weight=1)
        ttk.Label(self, textvariable=self.texto, padding=(16, 0, 16, 16), wraplength=430).pack(fill="x")
        self.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.after(100, self.bombear)
        if self.a.get("token") and self.a.get("servidor"):
            self.pantalla_jugar()
        else:
            self.pantalla_entrar()

    # Tk solo se toca desde su hilo: el resto deja aquí lo que quiera hacer
    def bombear(self):
        while not self.cola.empty():
            self.cola.get()()
        self.after(100, self.bombear)

    def fondo(self, trabajo, bien, mal=None):
        def hilo():
            try:
                r = trabajo()
                self.cola.put(lambda: bien(r))
            except (SinRed, Rechazado, ParcheMalo, ValueError, OSError) as e:
                self.cola.put(lambda e=e: (self.texto.set("No hay conexión con el servidor." if isinstance(e, SinRed) else str(e)), mal and mal(e)))
        threading.Thread(target=hilo, daemon=True).start()

    def limpiar(self):
        for w in self.marco.winfo_children():
            w.destroy()

    def campo(self, fila, nombre, clave, **k):
        ttk.Label(self.marco, text=nombre).grid(row=fila, column=0, sticky="w", pady=4, padx=(0, 10))
        e = ttk.Entry(self.marco, textvariable=self.v[clave], **k)
        e.grid(row=fila, column=1, sticky="ew", pady=4)
        return e

    def pantalla_entrar(self):
        self.limpiar()
        self.campo(0, "Dirección del servidor", "servidor")
        self.campo(1, "Usuario", "usuario")
        self.campo(2, "Contraseña", "clave", show="•").bind("<Return>", lambda _: self.entrar())
        self.b = ttk.Button(self.marco, text="Entrar", command=self.entrar)
        self.b.grid(row=3, column=1, sticky="e", pady=(10, 0))

    def entrar(self):
        self.texto.set("Entrando…")
        self.b.state(["disabled"])
        url, u, c = self.v["servidor"].get(), self.v["usuario"].get().strip(), self.v["clave"].get()
        self.v["clave"].set("")

        def trabajo():
            s = Servidor(url)
            return s.url, s.pedir("POST", "/api/cliente/entrar", dict(usuario=u, clave=c))

        def bien(r):
            self.a.update(servidor=r[0], usuario=r[1]["nombre"], token=r[1]["token"])
            guardar_ajustes(self.a)
            self.texto.set("")
            self.pantalla_jugar()
        self.fondo(trabajo, bien, lambda e: self.b.state(["!disabled"]))

    def pantalla_jugar(self):
        self.limpiar()
        self.srv = Servidor(self.a["servidor"], self.a["token"])
        ttk.Label(self.marco, text="Locke").grid(row=0, column=0, sticky="w", pady=4)
        self.lista = ttk.Combobox(self.marco, state="readonly")
        self.lista.grid(row=0, column=1, columnspan=2, sticky="ew", pady=4)
        for f, (n, k, tipos) in enumerate((("melonDS.exe", "melonds", [("melonDS", "*.exe")]), ("Tu HeartGold original", "original", [("ROM de DS", "*.nds")])), 1):
            self.campo(f, n, k)
            ttk.Button(self.marco, text="Elegir…", command=lambda k=k, t=tipos: self.elegir(k, t)).grid(row=f, column=2, padx=(6, 0))
        self.b = ttk.Button(self.marco, text="Jugar", command=self.jugar)
        self.b.grid(row=3, column=1, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(self.marco, text="Cambiar de cuenta", command=self.olvidar).grid(row=3, column=0, sticky="w", pady=(10, 0))
        self.b.state(["disabled"])

        def bien(l):
            self.lockes = [x for x in l if x["final_sha"]]
            self.lista["values"] = [x["nombre"] for x in self.lockes]
            if self.lockes:
                i = next((i for i, x in enumerate(self.lockes) if x["id"] == self.a.get("locke")), 0)
                self.lista.current(i)
                self.b.state(["!disabled"])
            else:
                self.texto.set("Todavía no hay ningún locke listo. El administrador tiene que crearlo en la web.")
        self.fondo(lambda: self.srv.pedir("GET", "/api/lockes"), bien, lambda e: isinstance(e, Rechazado) and e.codigo == 401 and self.pantalla_entrar())

    def elegir(self, k, tipos):
        r = filedialog.askopenfilename(filetypes=tipos)
        if r:
            self.v[k].set(os.path.normpath(r))

    def olvidar(self):
        if not self.jugando:
            self.a.pop("token", None)
            guardar_ajustes(self.a)
            self.pantalla_entrar()

    def jugar(self):
        l, m, o = self.lockes[self.lista.current()], self.v["melonds"].get(), self.v["original"].get()
        if not os.path.isfile(m) or not os.path.isfile(o):
            self.texto.set("Elige dónde está tu melonDS.exe y tu HeartGold original.")
            return
        self.a.update(melonds=m, original=o, locke=l["id"])
        guardar_ajustes(self.a)
        self.b.state(["disabled"])
        self.texto.set("Preparando la ROM del locke…")

        def bien(ruta):
            self.jugando = True
            Sesion(self.srv, l, m, ruta, lambda t: self.cola.put(lambda: self.texto.set(t)), lambda: self.cola.put(self.acabado)).start()
        self.fondo(lambda: preparar_rom(self.srv, l, o), bien, lambda e: self.b.state(["!disabled"]))

    def acabado(self):
        self.jugando = False
        self.b.state(["!disabled"])

    def cerrar(self):
        if self.jugando and not messagebox.askokcancel("Sincrolocke", "Si cierras el lanzador dejarán de enviarse tus datos y saldrá un aviso en el locke. ¿Cerrar?"):
            return
        self.destroy()


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(1)          # sin esto Windows la muestra borrosa
    Ventana().mainloop()

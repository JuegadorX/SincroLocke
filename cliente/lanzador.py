"""Ventana del lanzador: entrar una vez, elegir locke y jugar. Usa los colores de la web en modo oscuro."""
import ctypes, os, queue, sys, threading, time, tkinter as tk, webbrowser
from tkinter import filedialog, messagebox

from .nucleo import Sesion, buscar_archivos, buscar_carpeta, cargar_ajustes, guardar_ajustes, preparar_partida, preparar_rom, subir_partidas
from .parche import ParcheMalo
from .red import Rechazado, Servidor, SinRed, normalizar

PAPEL, HOJA, TINTA, SUAVE, LINEA = "#171926", "#20233a", "#f0ead9", "#a5a5b8", "#3a3e5a"
ORO, BIEN, MAL = "#f0b93e", "#58c07a", "#f0837a"
LETRA, NEGRITA = "Segoe UI", "Segoe UI Semibold"
AQUI = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "cliente")
ICONO = os.path.join(AQUI, "icono.ico")


def direccion_fija():
    """Si el exe se construyó con cliente/servidor.txt, ya sabe a qué web conectarse y no la pregunta."""
    try:
        with open(os.path.join(AQUI, "servidor.txt"), encoding="utf8") as f:
            return normalizar(f.read())
    except (OSError, ValueError):
        return None


class Ventana(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Sincrolocke")
        self.configure(bg=PAPEL)
        self.e = self.winfo_fpixels("1i") / 96                  # escala de la pantalla
        self.minsize(self.px(500), self.px(200))
        self.resizable(False, False)
        self.adornar()
        self.a, self.cola, self.jugando = cargar_ajustes(), queue.Queue(), False
        self.fija = direccion_fija()
        buscar_carpeta(self.a)
        if self.fija and self.a.get("servidor") != self.fija:   # la sesión guardada era de otra web
            self.a.pop("token", None)
            self.a["servidor"] = self.fija
        self.v = {k: tk.StringVar(value=self.a.get(k, "")) for k in ("servidor", "usuario", "melonds", "original")}
        self.v["clave"], self.texto = tk.StringVar(), tk.StringVar()
        self.cabecera = tk.Frame(self, bg=HOJA)
        self.cabecera.pack(fill="x")
        tk.Frame(self, bg=LINEA, height=1).pack(fill="x")
        self.marco = tk.Frame(self, bg=PAPEL)
        self.marco.pack(fill="both", expand=True, padx=self.px(22), pady=self.px(20))
        self.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.after(100, self.bombear)
        if self.a.get("token") and self.a.get("servidor"):
            self.pantalla_lockes()
        else:
            self.pantalla_entrar()

    def px(self, n):
        return round(n * self.e)

    def adornar(self):
        try:
            self.iconbitmap(default=ICONO)
            self.update_idletasks()                             # barra de título oscura (Windows 10 2004 o posterior)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.windll.user32.GetParent(self.winfo_id()), 20, ctypes.byref(ctypes.c_int(1)), 4)
        except (tk.TclError, OSError):
            pass

    # Tk solo se toca desde su hilo: el resto deja aquí lo que quiera hacer
    def bombear(self):
        while not self.cola.empty():
            self.cola.get()()
        self.after(100, self.bombear)

    def fondo(self, trabajo, bien, mal=None):
        """Hace `trabajo` en otro hilo. Si entretanto se cambia de pantalla, el resultado se descarta."""
        pantalla = self.pantalla

        def llega(f, *a):
            if pantalla is self.pantalla:
                f(*a)

        def falla(e):
            if isinstance(e, Rechazado) and e.codigo == 401 and self.a.get("token"):
                self.jugando = False
                self.olvidar("Tu sesión ha caducado. Entra otra vez.")
                return
            self.decir("No hay conexión con el servidor." if isinstance(e, SinRed) else str(e), MAL)
            if mal:
                mal()

        def hilo():
            try:
                r = trabajo()
                self.cola.put(lambda: llega(bien, r))
            except (SinRed, Rechazado, ParcheMalo, ValueError, OSError) as e:
                self.cola.put(lambda e=e: llega(falla, e))
        threading.Thread(target=hilo, daemon=True).start()

    # --- piezas ---
    def rotulo(self, padre, texto, tam=10, color=TINTA, letra=LETRA, **k):
        return tk.Label(padre, text=texto, bg=padre["bg"], fg=color, font=(letra, tam), anchor="w", justify="left", bd=0, padx=0, pady=0, **k)

    def boton(self, padre, texto, accion, principal=False, grande=False):
        """Devuelve (borde, botón). El borde se ilumina al pasar por encima o al llegar con el teclado."""
        borde = tk.Frame(padre, bg=TINTA if principal else LINEA)
        b = tk.Button(borde, text=texto, command=accion, relief="flat", bd=0, highlightthickness=0, cursor="hand2",
                      font=(NEGRITA if principal else LETRA, 12 if grande else 10), padx=self.px(14), pady=self.px(8 if grande else 4),
                      bg=TINTA if principal else HOJA, fg=PAPEL if principal else TINTA, disabledforeground=SUAVE,
                      activebackground=ORO if principal else LINEA, activeforeground=PAPEL if principal else TINTA)
        b.pack(fill="both", expand=True, padx=1, pady=1)
        b.bind("<Return>", lambda _: b.invoke())
        self.iluminar(borde, b, borde["bg"])
        return borde, b

    def iluminar(self, borde, w, normal):
        for ev, c in (("<Enter>", ORO), ("<FocusIn>", ORO), ("<Leave>", normal), ("<FocusOut>", normal)):
            w.bind(ev, lambda _, c=c: borde.configure(bg=c), add="+")

    def activar(self, b, si, principal=True):
        b.configure(state="normal" if si else "disabled", bg=(TINTA if principal else HOJA) if si else LINEA, cursor="hand2" if si else "arrow")

    def panel(self):
        borde = tk.Frame(self.marco, bg=LINEA)
        borde.pack(fill="x", pady=(0, self.px(12)))
        p = tk.Frame(borde, bg=HOJA, padx=self.px(18), pady=self.px(16))
        p.pack(fill="both", expand=True, padx=1, pady=1)
        return p

    def campo(self, padre, nombre, clave, **k):
        self.rotulo(padre, nombre, letra=NEGRITA).pack(fill="x")
        borde = tk.Frame(padre, bg=LINEA)
        borde.pack(fill="x", pady=(self.px(4), self.px(12)))
        e = tk.Entry(borde, textvariable=self.v[clave], font=(LETRA, 11), bg=PAPEL, fg=TINTA, insertbackground=TINTA, relief="flat", bd=0,
                     selectbackground=ORO, selectforeground=PAPEL, **k)
        fondo = tk.Frame(borde, bg=PAPEL)
        fondo.pack(fill="x", padx=1, pady=1)
        e.pack(in_=fondo, fill="x", padx=self.px(9), pady=self.px(7))
        e.lift()
        self.iluminar(borde, e, LINEA)
        return e

    def pantalla_nueva(self, dentro):
        """Vacía la ventana y pinta la cabecera. `self.pantalla` identifica la pantalla actual."""
        self.pantalla = object()
        for w in self.marco.winfo_children() + self.cabecera.winfo_children():
            w.destroy()
        c = tk.Frame(self.cabecera, bg=HOJA, padx=self.px(18), pady=self.px(10))
        c.pack(fill="x")
        n = self.px(22)
        bola = tk.Canvas(c, width=n, height=n, bg=HOJA, highlightthickness=0)
        bola.pack(side="left", padx=(0, self.px(8)))
        m = self.px(1)
        bola.create_arc(m, m, n - m, n - m, start=0, extent=180, fill=ORO, outline="")
        bola.create_arc(m, m, n - m, n - m, start=180, extent=180, fill=TINTA, outline="")
        bola.create_rectangle(0, n * .44, n, n * .56, fill=HOJA, outline="")
        bola.create_oval(n * .3, n * .3, n * .7, n * .7, fill=HOJA, outline="")
        bola.create_oval(n * .39, n * .39, n * .61, n * .61, fill=TINTA, outline="")
        self.rotulo(c, "Sincrolocke", 12, letra=NEGRITA).pack(side="left")
        if dentro:
            self.salir = self.boton(c, "Cerrar sesión", self.olvidar)[1]
            self.salir.master.pack(side="right")
            self.rotulo(c, self.a.get("usuario", ""), color=SUAVE).pack(side="right", padx=self.px(12))
        self.texto.set("")

    def pie(self):
        self.estado = tk.Label(self.marco, textvariable=self.texto, bg=PAPEL, fg=SUAVE, font=(LETRA, 10), anchor="w", justify="left", wraplength=self.px(450))
        self.estado.pack(fill="x")

    def decir(self, texto, color=SUAVE):
        self.texto.set(texto)
        self.estado.configure(fg=color)

    # --- entrar ---
    def pantalla_entrar(self, aviso=""):
        self.pantalla_nueva(False)
        p = self.panel()
        self.rotulo(p, "Entra en Sincrolocke", 17, letra=NEGRITA).pack(fill="x", pady=(0, self.px(12)))
        campos = [] if self.fija else [self.campo(p, "Dirección de la web", "servidor")]
        campos += [self.campo(p, "Usuario", "usuario"), self.campo(p, "Contraseña", "clave", show="•")]
        for c in campos:
            c.bind("<Return>", lambda _: self.entrar())
        borde, self.b = self.boton(p, "Entrar", self.entrar, principal=True, grande=True)
        borde.pack(fill="x", pady=(self.px(4), 0))
        self.pie()
        self.decir(aviso or "Es la misma cuenta que en la web. Solo tendrás que entrar una vez.")
        next((c for c in campos if not c.get()), campos[-1]).focus_set()

    def entrar(self):
        if self.b["state"] == "disabled":
            return
        self.decir("Entrando…")
        self.activar(self.b, False)
        url, u, c = self.fija or self.v["servidor"].get(), self.v["usuario"].get().strip(), self.v["clave"].get()
        self.v["clave"].set("")

        def trabajo():
            s = Servidor(url)
            return s.url, s.pedir("POST", "/api/cliente/entrar", dict(usuario=u, clave=c))

        def bien(r):
            self.a.update(servidor=r[0], usuario=r[1]["nombre"], token=r[1]["token"])
            guardar_ajustes(self.a)
            self.pantalla_lockes()
        self.fondo(trabajo, bien, lambda: self.activar(self.b, True))

    def olvidar(self, aviso=""):
        if not self.jugando:
            self.a.pop("token", None)
            guardar_ajustes(self.a)
            self.pantalla_entrar(aviso)

    # --- tus lockes ---
    def pantalla_lockes(self):
        self.pantalla_nueva(True)
        self.srv = Servidor(self.a["servidor"], self.a["token"])
        f = tk.Frame(self.marco, bg=PAPEL)
        f.pack(fill="x", pady=(0, self.px(14)))
        self.rotulo(f, "Tus lockes", 17, letra=NEGRITA).pack(side="left")
        self.boton(f, "Actualizar", self.pantalla_lockes)[0].pack(side="right")
        lista = tk.Frame(self.marco, bg=PAPEL)
        lista.pack(fill="x")
        self.pie()
        self.decir("Cargando…")

        def bien(l):
            self.lockes = l
            for x in l:
                self.tarjeta(lista, x)
            self.decir("" if l else "Todavía no estás en ningún locke. Pide al administrador que te añada y pulsa Actualizar.")
            if l:
                self.decir("Comprobando tus partidas…")
                self.fondo(lambda: subir_partidas(self.srv, l, self.a.get("melonds"), self.a["usuario"]), subidas)

        def subidas(s):
            self.decir("Partida subida: " + ", ".join(s) + ". Ya puedes seguirla en el navegador." if s else "Tus partidas están al día.", BIEN)
        self.fondo(lambda: self.srv.pedir("GET", "/api/lockes"), bien)

    def tarjeta(self, padre, l):
        listo, n = bool(l["final_sha"]), l["jugadores"]
        borde = tk.Frame(padre, bg=LINEA)
        borde.pack(fill="x", pady=(0, self.px(10)))
        t = tk.Frame(borde, bg=HOJA, padx=self.px(18), pady=self.px(14), takefocus=listo, cursor="hand2" if listo else "arrow")
        t.pack(fill="x", padx=1, pady=1)
        self.rotulo(t, "›" if listo else "", 16, ORO).pack(side="right")
        self.rotulo(t, l["nombre"], 13, letra=NEGRITA, wraplength=self.px(380)).pack(fill="x")
        self.rotulo(t, ("1 jugador" if n == 1 else f"{n} jugadores") if listo else "El administrador aún no ha subido la ROM", color=SUAVE).pack(fill="x")
        if listo:
            for w in (t, *t.winfo_children()):
                w.bind("<Button-1>", lambda _: self.pantalla_locke(l))
            for ev in ("<Return>", "<space>"):
                t.bind(ev, lambda _: self.pantalla_locke(l))
            self.iluminar(borde, t, LINEA)

    # --- un locke ---
    def pantalla_locke(self, l):
        self.pantalla_nueva(True)
        self.locke = l
        f = tk.Frame(self.marco, bg=PAPEL)
        f.pack(fill="x", pady=(0, self.px(14)))
        borde, self.volver = self.boton(f, "‹ Tus lockes", self.pantalla_lockes)
        borde.pack(side="left")
        self.boton(f, "Ver en la web", lambda: webbrowser.open(f"{self.a['servidor']}/#locke={int(l['id'])}"))[0].pack(side="right")
        p = self.panel()
        self.rotulo(p, l["nombre"], 17, letra=NEGRITA, wraplength=self.px(420)).pack(fill="x", pady=(0, self.px(12)))
        self.elegibles = [self.archivo(p, "melonDS", "melonds", [("melonDS", "*.exe")]), self.archivo(p, "Tu HeartGold original", "original", [("ROM de DS", "*.nds")])]
        borde, self.b = self.boton(p, "Jugar", self.jugar, principal=True, grande=True)
        borde.pack(fill="x", pady=(self.px(8), 0))
        self.pie()
        nota = "Deja esta ventana abierta mientras juegas. Tu partida se guarda sola cada minuto."
        self.decir(nota)
        self.b.focus_set()
        if not all(os.path.isfile(self.v[k].get()) for k in ("melonds", "original")):
            def bien(r):
                for k, x in r.items():
                    self.v[k].set(x)
                for x in self.elegibles:
                    x.pintar()
                self.decir(nota)
            self.decir("Buscando melonDS y tu HeartGold…")
            self.fondo(lambda: buscar_archivos(self.a, l["base_sha"]), bien)

    def archivo(self, padre, nombre, clave, tipos):
        f = tk.Frame(padre, bg=HOJA)
        f.pack(fill="x", pady=(0, self.px(10)))
        borde, b = self.boton(f, "Elegir…", lambda: elegir())
        borde.pack(side="right", padx=(self.px(10), 0))
        self.rotulo(f, nombre, letra=NEGRITA).pack(fill="x")
        e = self.rotulo(f, "", wraplength=self.px(330))
        e.pack(fill="x")

        def pintar():
            r = self.v[clave].get()
            ok = os.path.isfile(r)
            e.configure(text=os.path.basename(r) if ok else "Sin elegir" if not r else "Ya no está donde estaba", fg=SUAVE if ok else ORO)

        def elegir():
            r = filedialog.askopenfilename(parent=self, title=nombre, filetypes=tipos)
            if r:
                self.v[clave].set(os.path.normpath(r))
                pintar()
        pintar()
        b.pintar = pintar
        return b

    def jugar(self):
        l, m, o = self.locke, self.v["melonds"].get(), self.v["original"].get()
        if not os.path.isfile(m) or not os.path.isfile(o):
            self.decir("Elige dónde están tu melonDS.exe y tu HeartGold original.", ORO)
            return
        self.a.update(melonds=m, original=o)
        guardar_ajustes(self.a)
        self.ocupar(True)
        self.decir("Preparando la ROM del locke…")

        def avisa(t):
            color = BIEN if t.startswith("En directo") else MAL if t.startswith(("Sin conexión", "El servidor no", "Error", "No se ha podido")) else SUAVE
            self.cola.put(lambda: self.decir(t, color))
        def preparar():
            ruta = preparar_rom(self.srv, l, o)
            return ruta, *preparar_partida(self.srv, l, m, ruta, self.a["usuario"])

        def seguir(ruta, nube, d, cual):
            self.decir("Preparando tu partida…")
            self.fondo(lambda: nube.quedarse(d, cual), lambda _: Sesion(self.srv, l, m, ruta, nube, avisa, lambda: self.cola.put(lambda: self.ocupar(False))).start(),
                       lambda: self.ocupar(False))

        def listo(r):
            if r[2].get("sin_guardar"):
                self.preguntar(*r, seguir)
            else:
                seguir(*r, r[2]["que"])
        self.fondo(preparar, listo, lambda: self.ocupar(False))

    def preguntar(self, ruta, nube, d, seguir):
        """Lo último se jugó en el navegador sin guardar dentro del juego: es lo único que melonDS no puede recoger solo."""
        def cuanto(x):
            if not x:
                return "partida nueva"
            t = x.get("momento") or (x.get("t") or 0) / 1000
            return ", ".join(p for p in (time.strftime("%d/%m a las %H:%M", time.localtime(t)) if t else "",
                                         f"{x['tiempo'] // 3600} h {x['tiempo'] // 60 % 60} min de juego" if x.get("tiempo") is not None else "") if p) or "sin fecha"

        def elegir(cual):
            self.pantalla_locke(self.locke)
            if cual:
                self.ocupar(True)
                seguir(ruta, nube, d, cual)
        remotas = nube.remoto["partidas"]
        remoto = cuanto(remotas.get("melonds" if d["punto"] else "sav"))
        self.jugando = False
        self.pantalla_nueva(True)
        p = self.panel()
        self.rotulo(p, "Lo último está en el navegador", 17, letra=NEGRITA).pack(fill="x", pady=(0, self.px(10)))
        t = f"Jugaste en el navegador ({cuanto(remotas.get('web'))}) y lo dejaste sin guardar dentro del juego. Ese autoguardado no se puede abrir en melonDS.\n\nÁbrelo en el navegador, guarda desde el menú del juego y vuelve. O sigue aquí desde lo último guardado: {remoto}."
        self.rotulo(p, t, color=SUAVE, wraplength=self.px(430)).pack(fill="x", pady=(0, self.px(12)))
        for texto, cual in (("Seguir desde lo último guardado", "bajar"), ("Volver", None)):
            self.boton(p, texto, lambda c=cual: elegir(c), principal=cual is None)[0].pack(fill="x", pady=(0, self.px(8)))
        self.pie()

    def ocupar(self, si):
        self.jugando = si
        self.b.configure(text="Jugando…" if si else "Jugar")
        self.activar(self.b, not si)
        for b in (self.volver, self.salir, *self.elegibles):
            self.activar(b, not si, principal=False)

    def cerrar(self):
        if self.jugando and not messagebox.askokcancel("Sincrolocke", "Si cierras el lanzador dejarán de enviarse tus datos, no habrá autoguardado y saldrá un aviso en el locke. ¿Cerrar?"):
            return
        self.destroy()


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(1)          # sin esto Windows la muestra borrosa
    Ventana().mainloop()

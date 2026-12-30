// Oscuro para todos, diga lo que diga el sistema, salvo quien elija el claro con el botón. Se carga antes de pintar para que no haya destello.
try { document.documentElement.classList.toggle("claro", localStorage.getItem("tema") === "claro"); } catch { /* sin almacenamiento, oscuro */ }

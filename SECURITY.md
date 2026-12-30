# Seguridad

Si encuentras un fallo, avisa en privado desde la pestaña **Security → Report a vulnerability** del repositorio, no en una issue pública.

## Servidor

- Escucha solo en `127.0.0.1`. El HTTPS lo pone Tailscale Funnel, sin abrir puertos en el router.
- Cualquiera puede crear una cuenta, pero nunca de administrador, y solo puede entrar en los lockes que el administrador marque como públicos. En los demás la tiene que añadir él. De un locke público, antes de entrar solo se ven el nombre, cuántos juegan y las plazas. A quien saca el administrador no se le deja volver. Hay un límite de cuentas nuevas por conexión y un máximo de 200 en total.
- Las contraseñas se guardan con scrypt. De las sesiones y los tokens solo se guarda la huella SHA-256.
- La cookie es `__Host-`, `HttpOnly`, `Secure` y `SameSite=Strict`. Todo lo que modifica algo exige además una cabecera propia y el mismo origen.
- El token del lanzador y de la versión de navegador no abre una sesión en la web, ni al revés. Con él se pueden ver los lockes en los que está el jugador y escribir en su chat, pero nunca administrar, aunque la cuenta sea de administrador. Un jugador solo puede leer su propia partida guardada y escribir sus propios datos. Cada cuenta puede tener cinco dispositivos con la sesión abierta; el sexto cierra la más antigua.
- Las partidas sincronizadas ocupan como mucho 12 MB por archivo y se guardan como datos. El servidor solo las abre para hacer un intercambio que los dos jugadores han aceptado, con ambos juegos cerrados: comprueba las sumas del archivo, cambia esos dos Pokémon del PC y conserva las partidas de antes. Ante cualquier duda, no toca nada. Solo puede escribir el último dispositivo que abrió la partida.
- Hay límite de intentos por dirección y por cuenta, y límites de tamaño y frecuencia en los envíos.
- Todo lo recibido se valida campo a campo. La web nunca interpreta como HTML lo que escriben los jugadores, y una CSP estricta bloquea cualquier script ajeno. Solo `/jugar/` permite además WebAssembly, que es lo que necesita el emulador.
- El chat de un locke solo lo ven sus miembros y el administrador. Cada mensaje lo puede borrar quien lo escribió o el administrador, y se guardan los últimos 1000.
- La pantalla en directo solo la ven los miembros del locke y el administrador. El servidor guarda en memoria la última imagen de cada jugador, solo mientras alguien mira, y nunca en disco. Quien juega ve cuántos le miran y quiénes son.
- El historial es de solo añadir: la propia base de datos rechaza cambios y borrados. Un locke entero solo se borra con `sincrolocke-gestion` y permisos de root en la máquina, nunca desde la web.
- El servicio corre con un usuario sin privilegios y aislado por systemd. Solo puede escribir en su carpeta de datos.

## Lanzador

- Lee la memoria del emulador con permiso de solo lectura, sin inyectar nada. Para el autoguardado le pide a melonDS que guarde o cargue su estado 8, con la misma tecla que usarías tú.
- Antes de sustituir una partida por la del servidor, aparta la que había con otro nombre.
- Solo se conecta por HTTPS con certificado válido (o a `localhost`) y no sigue redirecciones.
- No guarda la contraseña. El token se cifra con DPAPI, ligado a tu usuario de Windows.
- Comprueba con SHA-256 el parche descargado y la ROM resultante.

## Versión de navegador

- La ROM se prepara y se queda en el dispositivo. Al servidor solo van los datos del locke, la partida y, mientras alguien mira, la imagen del juego.
- No guarda la contraseña. El token queda en el almacenamiento del navegador, ligado a esta web, y **Salir** lo borra.
- De terceros solo carga los dibujos de los Pokémon, al ver un locke. El emulador se compila desde un commit fijado y se sirve desde el propio servidor.

## Limitaciones conocidas

- Un jugador puede manipular su propio lanzador y falsear sus datos.
- Quien conozca un nombre de usuario puede agotar sus intentos y bloquearle el inicio de sesión durante un rato. Las sesiones ya abiertas siguen funcionando.
- Los dibujos se piden a GitHub, que ve la dirección IP de quien abre la web.
- El navegador envía la cookie de sesión a cualquier otra web publicada con el mismo nombre en otro puerto.
- Al registrarse se puede saber si un nombre de usuario ya existe.

## Dependencias

Las versiones están fijadas con sus huellas y las acciones de CI, por commit. Para renovarlas:

```sh
pip-compile --generate-hashes --strip-extras --allow-unsafe -o requisitos.txt requisitos.in
```

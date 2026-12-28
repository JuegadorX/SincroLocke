# Seguridad

Si encuentras un fallo, avisa en privado desde la pestaña **Security → Report a vulnerability** del repositorio, no en una issue pública.

## Servidor

- Escucha solo en `127.0.0.1`. El HTTPS lo pone Tailscale Funnel, sin abrir puertos en el router.
- Cualquiera puede crear una cuenta, pero nunca de administrador, y no ve ningún locke hasta que el administrador la añade. Hay un límite de cuentas nuevas por conexión y un máximo de 200 en total.
- Las contraseñas se guardan con scrypt. De las sesiones y los tokens solo se guarda la huella SHA-256.
- La cookie es `__Host-`, `HttpOnly`, `Secure` y `SameSite=Strict`. Todo lo que modifica algo exige además una cabecera propia y el mismo origen.
- El token del lanzador no sirve para entrar en la web, ni al revés. Un jugador solo puede escribir sus propios datos.
- Hay límite de intentos por dirección y por cuenta, y límites de tamaño y frecuencia en los envíos.
- Todo lo recibido se valida campo a campo. La web nunca interpreta como HTML lo que escriben los jugadores, y una CSP estricta bloquea cualquier script ajeno.
- El historial es de solo añadir: la propia base de datos rechaza cambios y borrados.
- El servicio corre con un usuario sin privilegios y aislado por systemd. Solo puede escribir en su carpeta de datos.

## Lanzador

- Abre el emulador con permiso de solo lectura. No modifica la partida ni inyecta nada.
- Solo se conecta por HTTPS con certificado válido (o a `localhost`) y no sigue redirecciones.
- No guarda la contraseña. El token se cifra con DPAPI, ligado a tu usuario de Windows.
- Comprueba con SHA-256 el parche descargado y la ROM resultante.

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

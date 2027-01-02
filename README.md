# Sincrolocke

Randomlocke de Pokémon HeartGold entre amigos, vigilado en tiempo real. Se juega en el navegador del móvil o del ordenador, sin instalar ningún emulador, y la partida se lee mientras juegas. En la web del grupo se ve al momento:

- el primer Pokémon de cada ruta y si se capturó
- quién ha muerto, dónde y contra qué
- el equipo y las cajas de cada jugador, con naturaleza, habilidad, movimientos, IV y EV
- el nivel máximo antes de cada gimnasio y por dónde va cada uno
- avisos cuando algo huele a trampa
- la pantalla en directo de quien juega
- un chat para cada locke

Y con un botón, el equipo vivo de cualquiera sale listo para importarlo en [Pokémon Showdown](https://play.pokemonshowdown.com/) y hacer torneos.

El repositorio no incluye ningún juego. Cada jugador necesita su propia copia de HeartGold. El emulador va incluido: es una compilación de DeSmuME a partir de [desmume-wasm](https://github.com/44670/desmume-wasm).

## Para jugar

Entra en la web del grupo, pulsa **Crear cuenta** y, si hay un locke público, di que sí cuando te pregunte si quieres entrar. En los demás lockes tiene que añadirte el administrador. Funciona en iPhone, Android y ordenador.

1. En el ordenador, entra en la web del grupo, abre tu locke y pulsa **Jugar**. En el móvil, abre antes `/jugar/` e instálala: en el iPhone, hazlo con Safari y pulsa **Compartir → Añadir a pantalla de inicio**; sin ese paso, iOS puede borrar la partida del móvil.
2. La primera vez, elige tu HeartGold original en `.nds`. El archivo no sale de tu dispositivo.
3. En el móvil salen los botones en pantalla; en el ordenador valen el teclado, el ratón y un mando. En **Controles y copias**, junto a **Jugar**, se cambian las teclas y los botones del mando, y desde el menú ☰ del juego se colocan y agrandan los de la pantalla del móvil. El botón **×1** acelera el juego a ×2 y ×3, hasta donde llegue el dispositivo.
4. El volumen se cambia con la barra del menú ☰; en el ordenador está también debajo de las pantallas. Si juegas con mando en el móvil, en ese menú puedes ocultar los botones de la pantalla para ver el juego más grande.

**Guardar y salir** te devuelve al locke. Si ya has entrado en la web, no hace falta escribir la contraseña otra vez en ese navegador, y al cerrar la sesión en un sitio se cierra en los dos.

La página del locke es la misma en la web, en la app y en el menú de pausa ☰ (**Ver el locke**): jugadores, rutas, niveles, cementerio, cajas, historial y chat.

### Avisos mientras juegas

Encima del juego, sin pararlo, sale un aviso:

- al entrar en una ruta con Pokémon salvajes de la que aún no tienes el tuyo. Si allí solo salen en el agua, avisa cuando tengas una caña o la MO de Surf;
- en el primer combate de la ruta: si ese es el que cuenta, o si es repetido (ya tenías uno de su línea evolutiva) y puedes saltártelo;
- al entrar en combate con un Pokémon de evento: que es legal y no gasta el de la ruta.

Lo decide el servidor con las mismas reglas del historial, así que sin conexión no salen.

### Repartir Exp y Destello para todos

Al dar un paso, cada jugador recibe en la mochila un **Repartir Exp** y una **MT que enseña Destello**. Tiene que ser andando porque así es seguro que no está guardando ni con la mochila abierta.

Las ROM randomizadas cambian lo que enseñan las MT. Si alguna de la suya enseña Destello, recibe esa. Si no, la app le presta una que no tenga, de un número que aprenden casi todas las especies: enseña Destello hasta que la gasta, y después ese número vuelve al ataque de su ROM. Si entretanto consigue una de verdad con el mismo número, la primera que use será Destello y la otra, su ataque. La descripción en la mochila es siempre la del ataque de su ROM.

No se modifican ni las ROM ni las partidas guardadas: se hace en la memoria del emulador (`servidor/web/jugar/regalos.js`), y los objetos quedan en la partida cuando el jugador guarda. Se dan una vez. Si vuelve a un punto anterior, los recibe de nuevo, y si muere un Pokémon que sabía Destello, recibe otra MT. Queda anotado en el historial.

### Pokémon de evento

Los Pokémon fijos del mapa contra los que se combate son legales y van aparte: se pueden capturar aunque ya tengas el de la ruta, y no lo gastan. Son el árbol de la Ruta 36, el Gyarados del Lago de la Furia, los Snorlax, el Lapras de la Cueva Unión, los Electrode de la base Rocket y los legendarios, también los que van de ruta en ruta. La app los reconoce porque el juego enciende una marca al empezar esos combates, así que da igual qué Pokémon haya puesto el randomizador. Las trampas del suelo de la base Rocket no la encienden: cuentan como salvajes normales. Los regalos y los huevos no son un combate, así que nunca han dado aviso.

Si alguien derrota al de la Ruta 36 o huye, el administrador puede devolvérselo desde la pestaña **Rutas**. La próxima vez que ese jugador dé un paso fuera de esa ruta, su app apaga en la memoria del juego la marca que lo esconde, y el árbol vuelve a estar en su sitio. Queda anotado en el historial. Solo se puede con ese.

### Huevos

La pestaña **Huevos** enseña lo que le ha salido a cada uno, con una fila por quien da el huevo (el Sr. Pokémon, Primo o la guardería). La app sabe que un Pokémon salió de un huevo porque el juego le pone nivel de captura 0, así que también salen los que se abrieron antes de que existiera la pestaña; de esos se apunta la especie que fueran entonces, aunque ya hubieran evolucionado. Lo apuntado se queda aunque el Pokémon evolucione, se intercambie o se libere. De los huevos sin abrir no se dice nada.

### Casino sin azar

Cada tablero nuevo de Giravoltorb se comprueba antes de que salgan las pistas. Si obliga a arriesgar, la app recoloca sus mismas cartas hasta que se pueda acabar girando solo cartas seguras (`servidor/web/jugar/casino.js`). El nivel y las fichas que da no cambian, y es igual para todos. Se hace en la memoria del emulador: ni la ROM ni la partida guardada se tocan.

### Carameloraros por medalla

Cada medalla da **10 Carameloraros**. El servidor cuenta las medallas que lleva el jugador y los que ya ha recibido, y la app le pone los que falten al dar un paso, así que las medallas de antes también cuentan. Si vuelve a un punto anterior de la partida, los recibe de nuevo. La cantidad es `CARAMELOS` en `servidor/reglas.py`. El nivel máximo de cada gimnasio sigue valiendo igual.

### Ver la pantalla de otro en directo

Debajo del equipo de cada jugador está **Ver en directo**. Se enciende cuando esa persona está jugando. Puedes abrir hasta cuatro a la vez y poner cualquiera a pantalla completa. Van las dos pantallas, sin sonido, a unas 5 imágenes por segundo o menos según la conexión y el dispositivo. Cualquiera del locke puede mirar sin pedir permiso, y quien juega ve cuántos le miran junto al botón ☰ y, dentro de ese menú, quiénes son.

Las imágenes pasan por la Raspberry y gastan en torno a 0,6 Mbps de subida por espectador, algo más si ve varias. Por eso hay un máximo de 12 personas mirando a la vez, que se cambia en `servidor/pantallas.py`. Si no mira nadie, no se envía nada.

Mientras juegas, un 💬 junto al ☰ dice cuántos mensajes nuevos hay en el chat. Al abrir ese menú se ve el chat y se puede responder sin salir del juego.

En el chat se puede mencionar a alguien con `@usuario`, o a todos con `@everyone` o `@all`. Al escribir la @ salen los nombres. A quien esté jugando le aparece el mensaje encima del juego, sin salir ni pausar; tarda como mucho unos 10 segundos.

### Intercambios entre jugadores

El administrador los activa en **Añadir jugadores → Permitir intercambios**:

1. En la pestaña **Intercambios** eliges qué das, a quién y qué quieres. El otro lo acepta o lo rechaza.
2. Los dos dejáis el Pokémon **en el PC**, guardáis desde el menú del juego y salís.
3. Medio minuto después, cualquiera de los dos pulsa **Hacer el cambio**. Si falta algo, dice qué.

Al volver a abrir el juego, cada uno tiene en su caja el del otro, con su nivel, ataques, IV y objeto. No evolucionan por el cambio. Como en cualquier intercambio, ganan más experiencia y pueden no obedecer si tienen demasiado nivel para tus medallas. Los muertos y los huevos no se pueden cambiar.

### Autoguardado y cambio de dispositivo

El juego se guarda solo cada minuto, aunque no guardes dentro del juego. La copia del servidor se renueva cada tres minutos, al guardar dentro del juego y al cerrar. Si abres la partida en otro dispositivo con tu cuenta, sigue por donde ibas, y la que quede abierta en el anterior deja de enviarse.

Si has jugado en dos sitios sin conexión, sigue la partida más reciente. Una recién empezada no sustituye a otra con progreso. La descartada se conserva en **Controles y copias → Copias de seguridad**. Ahí también se puede guardar la partida en un `.sav` o traer una de fuera.

## Para el administrador

1. Randomiza tu HeartGold, por ejemplo con [Universal Pokemon Randomizer ZX](https://github.com/Ajarmar/universal-pokemon-randomizer-zx): una vez por jugador para que cada uno tenga su semilla, o una sola para todos.
2. En la web, crea un locke y elige la ROM original y las randomizadas. El navegador calcula las diferencias y sube solo eso: las ROM no salen de tu ordenador. Si hay varias, el servidor reparte una al azar a cada jugador.
3. Pasa la dirección de la web a tus amigos para que creen su cuenta. Después, dentro del locke, pulsa **Añadir jugadores** y marca quién juega. Si lo haces **público**, cada uno entra solo al crear su cuenta, mientras queden ROM libres.

Cualquiera que tenga la dirección puede crear una cuenta, entrar en un locke público y ver las partidas de los demás. Cuando estéis todos, desmarca **Locke público**. Si sacas a alguien, no puede volver a entrar por su cuenta.

Todos tienen que partir de la misma edición e idioma que tú. Al preparar el juego se comprueba con SHA-256 que la ROM final es idéntica. Cuando alguien empieza a jugar, su ROM ya no se puede cambiar. Si después entra más gente en un locke con ROM distintas, añade más desde **Añadir jugadores**.

### Varias ROM con los mismos ajustes

Guarda tus ajustes en el randomizador (**Save Settings**) y repite esta orden cambiando el nombre de salida. Cada vez usa una semilla nueva:

```sh
java -Xmx4096M -jar PokeRandoZX.jar cli -s ajustes.rnqs -i original.nds -o jugador_1.nds
```

### Evoluciones por intercambio, a nivel

`herramientas/evoluciones.mjs` cambia en unas ROM ya hechas las evoluciones por intercambio por evoluciones a nivel. No toca nada más, así que la semilla y las partidas siguen valiendo. Haunter, Kadabra, Machoke y Graveler evolucionan a nivel 37; la lista completa está en el propio archivo. Con Node:

```sh
node herramientas/evoluciones.mjs original.nds carpeta_con_las_roms carpeta_nueva
```

Si el locke ya ha empezado, copia el `cambio.roms` resultante al servidor y cambia las ROM de todos a la vez:

```sh
sudo sincrolocke-gestion cambiar-roms NÚMERO_DEL_LOCKE < cambio.roms
```

Cada jugador tendrá que elegir otra vez su HeartGold original.

### Movimientos y evoluciones de cada ROM

Al pulsar un Pokémon, su ficha dice a qué niveles aprende movimientos él y sus evoluciones, cómo evoluciona y qué hacen su naturaleza, su habilidad y cada ataque, según la ROM de ese jugador. Los movimientos por encima de su nivel salen como «???»: el servidor no dice cuáles son hasta que llega. La ficha enseña también su amistad y, si evoluciona por belleza como Feebas, su belleza, con lo que le falta para evolucionar; se actualizan mientras juega. Los textos y los números salen de esa ROM y se guardan solo en tu servidor: en este repositorio no hay ninguno. Al crear un locke o añadir ROM, la web lo guarda sola. Para las ROM que ya estaban, o las que pongas con `cambiar-roms`, hay que sacarlo de los `.nds`:

```sh
node herramientas/aprende.mjs aprende.json carpeta_con_las_roms
sudo sincrolocke-gestion aprende < aprende.json          # en el servidor
```

### Calculadora de daño

En la pestaña **Calculadora** se eligen dos Pokémon, del equipo o las cajas de cualquiera o puestos a mano, y sale cuánto se quitan con cada ataque y en cuántos golpes caen, además de a qué tipos es débil cada uno y por cuánto. Se pueden cambiar el nivel, los PS, los estados, las subidas de estadísticas y el clima. Usa la potencia de los ataques de vuestra ROM y tiene dos reglas: las de HeartGold y las de Showdown, para los torneos. También se pueden elegir los equipos tal como se guardaron para el torneo en marcha: durante la inscripción solo sale el tuyo; con el cuadro hecho, los de todos, y un botón te pone contra tu rival. Las cuentas se han comparado con el simulador de Pokémon Showdown, y `tests/danos.json` guarda una muestra.

### SOT y torneos en Showdown

Cada tarjeta lleva el **SOT** del equipo (*strength of team*), un número al estilo ELO: `800 · log10(suma) − 500`, donde la suma son las seis estadísticas de cada Pokémon vivo del equipo, con su nivel, IV, EV y naturaleza y las estadísticas base de la generación de la ROM. Un equipo recién empezado ronda los 1000 puntos, y tener el doble de estadísticas que otro son unos 240 más. No cuenta tipos, movimientos ni habilidades. Las tarjetas y las columnas van de más a menos SOT. El cálculo está en `servidor/fuerza.py`.

En la pestaña **Torneos**, el administrador pulsa **Organizar torneo Showdown** y pone la fecha y hora límite:

1. Hasta entonces, cada uno se apunta con el equipo que lleva. Queda guardado y puede seguir con su partida: suba lo que suba o muera quien muera, en el torneo juega ese. Mientras la inscripción está abierta puede cambiarlo por el de ese momento o borrarse, y nadie ve el de los demás.
2. A la hora límite, o cuando el administrador la cierre, el cuadro se hace solo con los apuntados, por SOT (1 contra 4 y 2 contra 3; 1 contra 8, 4 contra 5…). Si no salen las cuentas, los primeros pasan directos a la segunda ronda.
3. El equipo guardado se copia ahí mismo para Showdown, y también se ve el del rival.
4. Al acabar, los dos dicen quién ha ganado. Si coinciden, el cuadro avanza. Si no, pueden corregirlo, o decide el administrador, y queda a la vista que lo decidió él.
5. Quien gana lleva un trofeo en su tarjeta.

**Exportar a Showdown** copia especie, mote, nivel, habilidad, objeto, naturaleza, IV, EV, felicidad y movimientos. Los muertos y los huevos no van. La web compara la ROM con cada generación y dice en qué formato *Custom Game* jugar para que coincidan las estadísticas y los movimientos. Ese formato solo aparece en Showdown al retar a alguien (**Find a user** → **Challenge**), no en la portada. Si el randomizador ha puesto estadísticas base aleatorias, avisa: Showdown no puede copiarlas.

Si algo se registra mal, puedes anular un encuentro o una muerte. La anulación queda en el historial con tu nombre y el motivo.

## Instalar el servidor en una Raspberry Pi

Necesitas Raspberry Pi OS con Python 3.10 o posterior y [Tailscale](https://tailscale.com/) con Funnel activado.

```sh
git clone https://github.com/JuegadorX/SincroLocke.git sincrolocke
cd sincrolocke
sudo ./despliegue/instalar.sh nombre.tu-red.ts.net
sudo sincrolocke-gestion crear-admin TU_NOMBRE
sudo tailscale funnel --bg 8765
```

Si el 8765 ya está ocupado, añade otro puerto al final de `instalar.sh` y úsalo también en Funnel. Funnel solo publica en los puertos 443, 8443 y 10000. Para convivir con otra web en la misma máquina:

```sh
sudo ./despliegue/instalar.sh nombre.tu-red.ts.net 8767
sudo tailscale funnel --bg --https=10000 8767
```

La dirección sería entonces `https://nombre.tu-red.ts.net:10000`. Las webs que comparten nombre reciben también las cookies de las demás, así que publica ahí solo servicios tuyos.

Para actualizar, `git pull` y repite `instalar.sh`. Si alguien olvida su contraseña: `sudo sincrolocke-gestion clave SU_NOMBRE`. Para borrar una cuenta que no está en ningún locke: `sudo sincrolocke-gestion borrar SU_NOMBRE`. Para borrar lockes enteros, con su historial y sus partidas: `sudo sincrolocke-gestion borrar-lockes 1 2`, con el número que sale en su dirección web. Antes de borrar enseña qué hay en cada uno y pide confirmación. Los datos están en `/var/lib/sincrolocke`.

## Qué detecta y qué no

| Situación | Qué pasa |
| --- | --- |
| Cerrar sin guardar tras una muerte | La muerte ya está enviada y no se borra. Si se pierden más de 5 minutos de juego, además hay aviso |
| Cargar un estado del emulador | Aviso: el reloj del juego retrocede. Seguir desde el autoguardado no cuenta |
| Usar a un Pokémon muerto | Aviso |
| Capturar un segundo Pokémon en la ruta | Aviso |
| Cambiar un Pokémon y seguir desde una copia de antes, para tener los dos | Aviso: vuelve a tener uno que ya había cambiado |
| El primero de la ruta es de una línea evolutiva que ya tenía | Puede saltárselo sin aviso: cuenta el siguiente. Si lo captura, cuenta ese |
| Capturar un Pokémon de evento | Nada: es legal y no cuenta como el de la ruta |
| Pasarse del nivel máximo de un gimnasio | Aviso al ganar la medalla. Cuenta el equipo de antes del combate: subir de nivel durante la pelea vale |
| Jugar por fuera de Sincrolocke | Aviso al volver, si ha avanzado el tiempo de juego |
| Quedarse sin internet | Se guarda todo y se envía al volver la conexión |

El nivel máximo de cada gimnasio es el del Pokémon más alto del líder en el HeartGold original. Si tu randomizador cambia los niveles de los entrenadores, cambia también `topes` en `servidor/web/tablas.json`. La Liga y Rojo salen en la tabla, pero no se comprueban porque no dan medalla. Los combates intermedios (`intermedios`) también son los del juego original y solo orientan.

Los avisos no castigan a nadie: el grupo decide. Cada tarjeta lleva en rojo los que están sin revisar y, aparte, cuántos ha tenido en todo el locke; al tocarlo sale la lista completa. El administrador puede dar uno por revisado, y entonces solo cuenta en el total, o marcar que era un error, y entonces no cuenta en ninguno. Siempre escribe el motivo, y nada se borra del historial. Un cierre inesperado del emulador también puede provocar uno.

**Límite importante:** el emulador se ejecuta en el dispositivo del jugador. Alguien con conocimientos de programación podría modificarlo y enviar datos falsos. Esto frena las trampas habituales entre amigos, no a un atacante decidido.

Está probado con HeartGold en español y con Chrome. SoulSilver y otros idiomas usan las mismas estructuras, pero no se han probado.

## Versiones

Los cambios de cada versión están en [`servidor/web/novedades.json`](servidor/web/novedades.json). La web los enseña al pulsar el número de versión, y la primera de la lista es la que sale como actual.

## Desarrollo

```sh
python -m pip install --require-hashes -r requisitos.txt
python -m pip install --require-hashes -r requisitos-pruebas.txt
python -m pytest
python -m servidor.gestion crear-admin yo
python -m uvicorn --factory servidor.app:app --port 8765
```

`servidor/` es la API y la web, `servidor/web/jugar/` la app para jugar, `emulador/` lo necesario para compilar DeSmuME y `despliegue/` el servicio de systemd. La seguridad se explica en [SECURITY.md](SECURITY.md).

El emulador ya va compilado en `servidor/web/jugar/emu/`. Para rehacerlo hace falta [Emscripten](https://emscripten.org/):

```sh
./emulador/compilar.sh carpeta_de_trabajo
```

## Licencia

MIT, salvo el emulador: `emulador/` y `servidor/web/jugar/emu/` derivan de DeSmuME y son GPL-2.0-or-later ([texto](servidor/web/jugar/emu/COPYING)). El código fuente de lo compilado es el commit de desmume-wasm que indica `emulador/compilar.sh`, más `arreglos.patch` y `puente.cpp`.

La calculadora de daño sigue las cuentas de [Pokémon Showdown](https://github.com/smogon/pokemon-showdown), también MIT. Las estructuras de memoria salen de la documentación de [pret/pokeheartgold](https://github.com/pret/pokeheartgold). Los dibujos y los gritos los carga el navegador desde [PokeAPI/sprites](https://github.com/PokeAPI/sprites) y [PokeAPI/cries](https://github.com/PokeAPI/cries). Proyecto de aficionados sin relación con Nintendo, Game Freak ni The Pokémon Company.

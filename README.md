# Lumin

> ⚠️ **Solo Linux.** Hecho y probado en CachyOS (Arch Linux) + KDE Plasma 6. Los
> comandos de instalación (`pacman`, `paru`) son específicos de Arch — no se sabe
> si funciona en otras distros de Linux, y no funciona en Windows ni macOS.

Herramienta de mantenimiento para CachyOS: limpieza del sistema, actualizaciones y un
modo gaming reversible (basado en [GameMode](https://github.com/FeralInteractive/gamemode)).
Dos interfaces, misma lógica compartida en `core.py`.

## Uso

```bash
python3 ~/Proyectos/ProyectosPersonales/lumin/cli.py    # menú en terminal
python3 ~/Proyectos/ProyectosPersonales/lumin/gui.py    # ventana PyQt6
```

La GUI también está disponible como app normal del sistema ("Lumin" en el
lanzador de aplicaciones de KDE).

## Qué hace

- **Limpieza**: recorta la cache de pacman (`paccache`), lista y elimina paquetes
  huérfanos (con confirmación, nunca a ciegas), vacía caché de miniaturas y papelera,
  hace vacuum del journal (7 días), limpia flatpaks sin usar.
- **Actualizaciones**: abre una terminal interactiva (`paru -Syu` + `flatpak update`)
  para que puedas revisar/confirmar — no se actualiza nada desatendido en segundo plano.
- **Modo Gaming**: activa/desactiva GameMode para la sesión actual. Si no está
  instalado, ofrece instalarlo. Es reversible por diseño: si el proceso que lo
  activó muere, GameMode se desregistra solo.

  Al activarlo, GameMode aplica de forma temporal (y se revierte solo al
  desactivar): gobernador de CPU a "performance", GPU en modo de máximo
  rendimiento si el driver lo soporta, e inhibe el salvapantallas. **El toggle
  registra el PID de la propia app** (o un proceso centinela en el CLI), no el
  del juego — los efectos a nivel de sistema (CPU/GPU) benefician a cualquier
  juego abierto mientras esté activo, pero la prioridad de proceso/I/O más alta
  que GameMode también ofrece solo la recibe ese PID centinela. Para que un
  juego concreto la reciba también, tiene que lanzarse con `gamemoderun
  %command%` (p. ej. en las opciones de lanzamiento de Steam).

- **Juegos** (dentro de Modo Gaming): detecta los juegos instalados de Steam
  (lee `appmanifest_*.acf`, mismo patrón de parseo que ya usa el watcher
  `steam-install-notify` para notificar instalaciones), y por cada uno:
  - Muestra sus opciones de lanzamiento actuales y el FPS medio de sesiones
    anteriores.
  - Checkbox **"Mostrar overlay de MangoHud en pantalla"** (activado por
    defecto): si lo desmarcas, el HUD visual no aparece durante la partida
    (`no_display=1`), pero el registro de FPS sigue funcionando igual — son
    cosas independientes.
  - **Aplicar optimización y jugar**: envuelve las opciones de lanzamiento de
    ese juego en Steam con `gamemoderun mangohud %command%` (conservando
    cualquier variable de entorno que ya tuvieras puesta delante), configura
    MangoHud para registrar FPS automáticamente en una carpeta propia por
    juego (vía `MANGOHUD_CONFIG`, sin depender de saber el nombre del
    ejecutable), y lanza el juego (`xdg-open steam://rungameid/<appid>`).
    Requiere **Steam cerrado** al aplicar (evita que lo sobrescriba al
    guardar su propio estado). Antes de tocar nada, hace una copia de
    seguridad completa de `localconfig.vdf`, y solo modifica la línea
    `LaunchOptions` de ese juego concreto — todo el resto del archivo (el
    resto de tu biblioteca) queda intacto byte a byte.
  - **Restaurar original**: recupera `localconfig.vdf` desde esa copia de
    seguridad.
  - Los FPS se calculan promediando la columna `fps` de los CSV que MangoHud
    va dejando en `~/.local/share/gamemaint/mangohud_logs/<appid>/` cada
    sesión jugada con la optimización aplicada.
  - Botón **"Cerrar Steam"**: como aplicar/restaurar la optimización requiere
    Steam cerrado, este botón lo hace por ti — intenta primero un cierre
    limpio (`steam -shutdown`, el mecanismo propio de Steam) y solo si sigue
    vivo tras varios segundos recurre a `pkill`. Pide confirmación porque
    cierra también cualquier juego que tengas abierto en ese momento.

## Fuera de alcance (a propósito)

Nada de backups, firmware (`fwupdmgr`), cambios de gobernor de CPU, compositor o
mitigaciones del kernel — solo acciones seguras y reversibles.

## Requisitos

`python-pyqt6`, `python-vdf`, `pacman-contrib` (para `paccache`), `paru`,
`flatpak`, un terminal (`konsole`, `kitty` o `alacritty`) para la actualización
interactiva desde la GUI, `gamemode` (se puede instalar desde la propia app), y
`mangohud` para el FPS por juego. GameMode se controla por D-Bus con `busctl`
(viene con systemd), así que no hace falta `python-dbus`.

Steam puede ser el nativo o el de Flatpak (`com.valvesoftware.Steam`); se usa el
nativo si están los dos. Con el de Flatpak, MangoHud necesita la extensión
`org.freedesktop.Platform.VulkanLayer.MangoHud` y permiso para escribir en
`~/.local/share/gamemaint` (p. ej. `flatpak override --user
--filesystem=~/.local/share/gamemaint com.valvesoftware.Steam`).

## Instalación

```bash
bash install.sh   # dependencias + lanzador "Lumin" en el menú de KDE
```

Las acciones que tocan el sistema piden privilegios: `pkexec` desde la GUI (diálogo
gráfico), `sudo` desde el CLI (contraseña en terminal).

## Actualizaciones

- Quitada la dependencia `python-dbus`: GameMode se llama con `busctl`. Soporte
  para Steam en Flatpak. Arreglado el listado de huérfanos con el sistema en
  español (tamaño/fecha salían como "?"). Añadido `install.sh`.
- Rediseño de la GUI: pestañas (Limpieza / Actualizaciones / Gaming) en vez de
  todo apilado en una sola ventana, botones con icono y color según el tipo de
  acción (destacado para la principal de cada pestaña, en rojo las que cierran
  Steam), tooltips, ventana más ancha, y una barra de estado además del popup
  de resultado. El listado de juegos muestra ya el FPS medio junto al nombre.
- Creación inicial: `core.py` con toda la lógica (limpieza, actualizaciones, toggle
  de GameMode vía D-Bus), `cli.py` y `gui.py` como frontends finos sobre esa misma
  lógica, icono propio, `.desktop` para el lanzador de KDE.
- La app fija su propio icono de ventana y `desktopFileName` (necesario en Wayland
  para que KDE asocie la ventana con el icono del `.desktop` en vez de caer a uno
  genérico).
- Añadido el apartado **Juegos**: detección de la biblioteca de Steam, FPS por
  juego vía MangoHud, y un botón para aplicar GameMode+MangoHud a un juego
  concreto y lanzarlo directamente. La edición de `localconfig.vdf` de Steam es
  quirúrgica (solo la línea `LaunchOptions` del juego elegido, verificado con
  diff contra el resto de la biblioteca) y siempre precedida de una copia de
  seguridad completa, restaurable con un botón.

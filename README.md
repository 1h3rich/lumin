# gamemaint

Herramienta de mantenimiento para CachyOS: limpieza del sistema, actualizaciones y un
modo gaming reversible (basado en [GameMode](https://github.com/FeralInteractive/gamemode)).
Dos interfaces, misma lógica compartida en `core.py`.

## Uso

```bash
python3 ~/Proyectos/gamemaint/cli.py    # menú en terminal
python3 ~/Proyectos/gamemaint/gui.py    # ventana PyQt6
```

La GUI también está disponible como app normal del sistema ("gamemaint" en el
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

## Fuera de alcance (a propósito)

Nada de backups, firmware (`fwupdmgr`), cambios de gobernor de CPU, compositor o
mitigaciones del kernel — solo acciones seguras y reversibles.

## Requisitos

`python-pyqt6`, `python-dbus`, `pacman-contrib` (para `paccache`), `paru`, `flatpak`,
un terminal (`konsole`, `kitty` o `alacritty`) para la actualización interactiva desde
la GUI, y `gamemode` (se puede instalar desde la propia app).

Las acciones que tocan el sistema piden privilegios: `pkexec` desde la GUI (diálogo
gráfico), `sudo` desde el CLI (contraseña en terminal).

## Actualizaciones

- Creación inicial: `core.py` con toda la lógica (limpieza, actualizaciones, toggle
  de GameMode vía D-Bus), `cli.py` y `gui.py` como frontends finos sobre esa misma
  lógica, icono propio, `.desktop` para el lanzador de KDE.
- La app fija su propio icono de ventana y `desktopFileName` (necesario en Wayland
  para que KDE asocie la ventana con el icono del `.desktop` en vez de caer a uno
  genérico).

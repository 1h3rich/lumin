"""
Lógica compartida de gamemaint: limpieza del sistema, actualizaciones y
modo gaming reversible (GameMode). Sin prints ni UI — cli.py y gui.py
son los dos frontends que llaman a estas funciones.
"""
import os
import shutil
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

CONFIG = {
    "keep_pacman_versions": 2,
    "journal_retention_days": 7,
}

CACHE_DIR = Path.home() / ".cache" / "gamemaint"
GAMEMODE_PID_FILE = CACHE_DIR / "gamemode.pid"

GAMEMODE_BUS_NAME = "com.feralinteractive.GameMode"
GAMEMODE_PATH = "/com/feralinteractive/GameMode"
GAMEMODE_IFACE = "com.feralinteractive.GameMode"

TERMINALS = ["konsole", "kitty", "alacritty"]


@dataclass
class Result:
    ok: bool
    message: str
    data: Any = None


def run_privileged(cmd: list[str], elevate: str) -> Result:
    """elevate: 'pkexec' (GUI, diálogo gráfico) o 'sudo' (CLI, terminal interactiva)."""
    full_cmd = [elevate] + cmd
    try:
        proc = subprocess.run(full_cmd, capture_output=True, text=True)
    except FileNotFoundError:
        return Result(False, f"No se encontró «{elevate}» en el sistema.")
    if proc.returncode != 0:
        return Result(False, proc.stderr.strip() or f"«{' '.join(cmd)}» falló (código {proc.returncode})")
    return Result(True, proc.stdout.strip() or "Hecho.")


# ── Limpieza ─────────────────────────────────────────────────────────

def get_pacman_cache_size() -> Result:
    try:
        proc = subprocess.run(
            ["du", "-sh", "/var/cache/pacman/pkg"],
            capture_output=True, text=True
        )
        size = proc.stdout.split()[0] if proc.stdout else "?"
        return Result(True, size, {"size": size})
    except Exception as e:
        return Result(False, str(e))


def trim_pacman_cache(elevate: str) -> Result:
    keep = CONFIG["keep_pacman_versions"]
    return run_privileged(["paccache", "-rk", str(keep)], elevate)


def list_orphans() -> Result:
    proc = subprocess.run(["pacman", "-Qtdq"], capture_output=True, text=True)
    pkgs = [p for p in proc.stdout.strip().splitlines() if p]
    if not pkgs:
        return Result(True, "No hay paquetes huérfanos.", {"packages": []})
    details = []
    for pkg in pkgs:
        info = subprocess.run(["pacman", "-Qi", pkg], capture_output=True, text=True).stdout
        size = next((l.split(":", 1)[1].strip() for l in info.splitlines() if l.startswith("Installed Size")), "?")
        date = next((l.split(":", 1)[1].strip() for l in info.splitlines() if l.startswith("Install Date")), "?")
        details.append({"name": pkg, "size": size, "date": date})
    return Result(True, f"{len(pkgs)} paquete(s) huérfano(s).", {"packages": details})


def remove_orphans(pkgs: list[str], elevate: str) -> Result:
    if not pkgs:
        return Result(True, "Nada que eliminar.")
    return run_privileged(["pacman", "-Rns", "--noconfirm", *pkgs], elevate)


def clean_thumbnail_cache() -> Result:
    thumbs = Path.home() / ".cache" / "thumbnails"
    if not thumbs.exists():
        return Result(True, "No hay caché de miniaturas.")
    freed = 0
    for item in thumbs.rglob("*"):
        if item.is_file():
            freed += item.stat().st_size
    shutil.rmtree(thumbs, ignore_errors=True)
    thumbs.mkdir(parents=True, exist_ok=True)
    return Result(True, f"Liberados {freed / 1024 / 1024:.1f} MB de miniaturas.", {"freed_bytes": freed})


def empty_trash() -> Result:
    trash = Path.home() / ".local" / "share" / "Trash"
    files_dir = trash / "files"
    info_dir = trash / "info"
    count = 0
    for d in (files_dir, info_dir):
        if d.exists():
            for item in d.iterdir():
                count += 1
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink(missing_ok=True)
    return Result(True, f"Papelera vaciada ({count} elemento(s))." if count else "La papelera ya estaba vacía.")


def vacuum_journal(elevate: str) -> Result:
    days = CONFIG["journal_retention_days"]
    return run_privileged(["journalctl", f"--vacuum-time={days}d"], elevate)


def flatpak_cleanup_user() -> Result:
    proc = subprocess.run(["flatpak", "uninstall", "--unused", "--user", "-y"], capture_output=True, text=True)
    ok = proc.returncode == 0
    return Result(ok, proc.stdout.strip() or proc.stderr.strip() or "Nada que limpiar.")


def flatpak_cleanup_system() -> Result:
    # flatpak se autoeleva vía su propio D-Bus/polkit — no envolver en pkexec/sudo.
    proc = subprocess.run(["flatpak", "uninstall", "--unused", "--system", "-y"], capture_output=True, text=True)
    ok = proc.returncode == 0
    return Result(ok, proc.stdout.strip() or proc.stderr.strip() or "Nada que limpiar.")


# ── Actualizaciones ──────────────────────────────────────────────────

def find_terminal() -> Optional[str]:
    for term in TERMINALS:
        path = shutil.which(term)
        if path:
            return term
    return None


def launch_update_terminal() -> Result:
    """Para la GUI: abre una terminal interactiva con la actualización, el
    usuario debe estar presente para revisar/confirmar (AUR puede pedir
    confirmaciones, y una actualización completa desatendida es arriesgada)."""
    term = find_terminal()
    if not term:
        return Result(False, "No se encontró ningún terminal (konsole/kitty/alacritty).")
    inner = "paru -Syu; flatpak update; read -p 'Enter para cerrar'"
    try:
        subprocess.Popen([term, "-e", "bash", "-c", inner])
    except Exception as e:
        return Result(False, str(e))
    return Result(True, f"Actualización lanzada en {term}.")


def run_update_cli() -> Result:
    """Para el CLI: ya estamos en una terminal interactiva, se ejecuta directo."""
    proc1 = subprocess.run(["paru", "-Syu"])
    proc2 = subprocess.run(["flatpak", "update"])
    ok = proc1.returncode == 0 and proc2.returncode == 0
    return Result(ok, "Actualización completada." if ok else "Alguna actualización falló, revisa la salida de arriba.")


# ── Modo Gaming (GameMode) ───────────────────────────────────────────

def is_gamemode_installed() -> bool:
    return shutil.which("gamemoded") is not None


def install_gamemode(elevate: str) -> Result:
    return run_privileged(["pacman", "-S", "--noconfirm", "gamemode"], elevate)


def _gamemode_iface():
    import dbus
    bus = dbus.SessionBus()
    obj = bus.get_object(GAMEMODE_BUS_NAME, GAMEMODE_PATH)
    return dbus.Interface(obj, GAMEMODE_IFACE)


def gamemode_query(pid: int) -> Result:
    try:
        iface = _gamemode_iface()
        status = int(iface.QueryStatus(pid))
        return Result(True, "ok", {"status": status})
    except Exception as e:
        return Result(False, str(e))


def gamemode_register(pid: int) -> Result:
    try:
        iface = _gamemode_iface()
        iface.RegisterGame(pid)
        return Result(True, "Modo Gaming activado.")
    except Exception as e:
        return Result(False, f"No se pudo activar Modo Gaming: {e}")


def gamemode_unregister(pid: int) -> Result:
    try:
        iface = _gamemode_iface()
        iface.UnregisterGame(pid)
        return Result(True, "Modo Gaming desactivado.")
    except Exception as e:
        return Result(False, f"No se pudo desactivar Modo Gaming: {e}")


def gamemode_toggle_on_cli() -> Result:
    """Lanza un centinela desacoplado y lo registra, para el caso CLI
    (el proceso del propio CLI termina al volver al menú)."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    stale = gamemode_cli_status()
    if stale.data and stale.data.get("active"):
        return Result(True, "Modo Gaming ya estaba activo.")
    proc = subprocess.Popen(
        ["setsid", "sleep", "infinity"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    GAMEMODE_PID_FILE.write_text(str(proc.pid))
    result = gamemode_register(proc.pid)
    if not result.ok:
        proc.terminate()
        GAMEMODE_PID_FILE.unlink(missing_ok=True)
    return result


def gamemode_toggle_off_cli() -> Result:
    if not GAMEMODE_PID_FILE.exists():
        return Result(True, "Modo Gaming ya estaba desactivado.")
    pid = int(GAMEMODE_PID_FILE.read_text().strip())
    result = gamemode_unregister(pid)
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    GAMEMODE_PID_FILE.unlink(missing_ok=True)
    return result


def gamemode_cli_status() -> Result:
    """Comprueba si el centinela del PID file sigue vivo y registrado."""
    if not GAMEMODE_PID_FILE.exists():
        return Result(True, "inactivo", {"active": False})
    try:
        pid = int(GAMEMODE_PID_FILE.read_text().strip())
        os.kill(pid, 0)  # existe?
    except (ValueError, ProcessLookupError):
        GAMEMODE_PID_FILE.unlink(missing_ok=True)
        return Result(True, "inactivo (centinela muerto, limpiado)", {"active": False})
    q = gamemode_query(pid)
    active = q.ok and q.data and q.data.get("status") in (1, 2)
    return Result(True, "activo" if active else "inactivo", {"active": active, "pid": pid})

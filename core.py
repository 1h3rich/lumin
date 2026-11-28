"""
Lógica compartida de Lumin: limpieza del sistema, actualizaciones y
modo gaming reversible (GameMode). Sin prints ni UI — cli.py y gui.py
son los dos frontends que llaman a estas funciones.
"""
import csv
import json
import os
import re
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

CONFIG = {
    "keep_pacman_versions": 2,
    "journal_retention_days": 7,
    "fps_log_seconds": 60,
}

# Rutas de datos: se dejan con el nombre interno "gamemaint" (previo al
# renombrado a Lumin) para no perder/migrar lo ya guardado (historial de FPS,
# copias de seguridad de localconfig.vdf...). No son visibles para el usuario.
CACHE_DIR = Path.home() / ".cache" / "gamemaint"
GAMEMODE_PID_FILE = CACHE_DIR / "gamemode.pid"

GAMEMODE_BUS_NAME = "com.feralinteractive.GameMode"
GAMEMODE_PATH = "/com/feralinteractive/GameMode"
GAMEMODE_IFACE = "com.feralinteractive.GameMode"

TERMINALS = ["konsole", "kitty", "alacritty"]

# ── Juegos ───────────────────────────────────────────────────────────
GAMES_DATA_DIR = Path.home() / ".local" / "share" / "gamemaint"
GAMES_DB = GAMES_DATA_DIR / "games.json"
GAMES_BACKUPS_DIR = GAMES_DATA_DIR / "backups"
MANGOHUD_LOGS_DIR = GAMES_DATA_DIR / "mangohud_logs"

STEAM_NATIVE_DIR = Path.home() / ".local" / "share" / "Steam"
STEAM_FLATPAK_ID = "com.valvesoftware.Steam"
STEAM_FLATPAK_DIR = Path.home() / ".var" / "app" / STEAM_FLATPAK_ID / ".local" / "share" / "Steam"


def _steam_install() -> tuple[Path, bool]:
    """Devuelve (carpeta de Steam, es_flatpak). Prefiere la instalación
    nativa; si no existe y está la de Flatpak, usa esa."""
    if not (STEAM_NATIVE_DIR / "steamapps").exists() and (STEAM_FLATPAK_DIR / "steamapps").exists():
        return STEAM_FLATPAK_DIR, True
    return STEAM_NATIVE_DIR, False


STEAM_DIR, STEAM_IS_FLATPAK = _steam_install()
STEAMAPPS_DIR = STEAM_DIR / "steamapps"
STEAM_USERDATA_DIR = STEAM_DIR / "userdata"

GAME_EXCLUDE_PATTERNS = ("Steam Linux Runtime", "Proton", "Steamworks Common Redistributables")

_APPID_RE = re.compile(r'"appid"\s*"(\d+)"')
_NAME_RE = re.compile(r'"name"\s*"([^"]*)"')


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
        # LC_ALL=C: con el sistema en español pacman escribe "Tamaño de la
        # instalación" en vez de "Installed Size" y el parseo daría "?".
        info = subprocess.run(["pacman", "-Qi", pkg], capture_output=True, text=True,
                              env={**os.environ, "LC_ALL": "C"}).stdout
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


def _gamemode_call(method: str, pid: int) -> int:
    """Llama a GameMode por D-Bus con `busctl` (viene con systemd), sin
    depender de python-dbus. Devuelve el entero que responde GameMode."""
    proc = subprocess.run(
        ["busctl", "--user", "call", GAMEMODE_BUS_NAME, GAMEMODE_PATH,
         GAMEMODE_IFACE, method, "i", str(pid)],
        capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"},
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"busctl falló (código {proc.returncode})")
    # Salida: "i 0"
    return int(proc.stdout.split()[1])


def gamemode_query(pid: int) -> Result:
    try:
        status = _gamemode_call("QueryStatus", pid)
        return Result(True, "ok", {"status": status})
    except Exception as e:
        return Result(False, str(e))


def gamemode_register(pid: int) -> Result:
    try:
        if _gamemode_call("RegisterGame", pid) < 0:
            return Result(False, "GameMode rechazó el registro.")
        return Result(True, "Modo Gaming activado.")
    except Exception as e:
        return Result(False, f"No se pudo activar Modo Gaming: {e}")


def gamemode_unregister(pid: int) -> Result:
    try:
        _gamemode_call("UnregisterGame", pid)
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


# ── Juegos: detección, FPS por juego y enfoque de optimización ──────

def _read_games_db() -> dict:
    try:
        return json.loads(GAMES_DB.read_text())
    except Exception:
        return {}


def _write_games_db(data: dict):
    GAMES_DATA_DIR.mkdir(parents=True, exist_ok=True)
    GAMES_DB.write_text(json.dumps(data, indent=2))


def scan_installed_games() -> Result:
    if not STEAMAPPS_DIR.exists():
        return Result(True, "No se encontró biblioteca de Steam.", {"games": []})
    games = []
    for path in STEAMAPPS_DIR.glob("appmanifest_*.acf"):
        try:
            content = path.read_text(errors="ignore")
        except OSError:
            continue
        appid_m = _APPID_RE.search(content)
        name_m = _NAME_RE.search(content)
        if not (appid_m and name_m):
            continue
        name = name_m.group(1)
        if any(p.lower() in name.lower() for p in GAME_EXCLUDE_PATTERNS):
            continue
        games.append({"appid": appid_m.group(1), "name": name})
    games.sort(key=lambda g: g["name"].lower())
    return Result(True, f"{len(games)} juego(s) detectado(s).", {"games": games})


def is_steam_running() -> bool:
    return subprocess.run(["pgrep", "-x", "steam"], capture_output=True).returncode == 0


def kill_steam() -> Result:
    """Cierra Steam para poder editar localconfig.vdf con seguridad. Intenta
    primero un cierre limpio (steam -shutdown, el mecanismo propio de Steam)
    y solo si sigue vivo tras unos segundos recurre a pkill."""
    if not is_steam_running():
        return Result(True, "Steam ya estaba cerrado.")
    shutdown_cmd = (["flatpak", "run", STEAM_FLATPAK_ID, "-shutdown"] if STEAM_IS_FLATPAK
                    else ["steam", "-shutdown"])
    try:
        subprocess.run(shutdown_cmd, capture_output=True, timeout=15)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    for _ in range(10):
        time.sleep(0.5)
        if not is_steam_running():
            return Result(True, "Steam cerrado correctamente.")
    subprocess.run(["pkill", "-x", "steam"], capture_output=True)
    time.sleep(1)
    if is_steam_running():
        return Result(False, "No se pudo cerrar Steam.")
    return Result(True, "Steam cerrado (forzado, el cierre limpio no respondió).")


def _find_localconfig_vdf() -> Optional[Path]:
    if not STEAM_USERDATA_DIR.exists():
        return None
    candidates = list(STEAM_USERDATA_DIR.glob("*/config/localconfig.vdf"))
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def get_current_launch_options(appid: str) -> Result:
    path = _find_localconfig_vdf()
    if not path:
        return Result(False, "No se encontró localconfig.vdf de Steam.")
    try:
        import vdf
        with open(path, encoding="utf-8", errors="ignore") as f:
            data = vdf.load(f)
        apps = data["UserLocalConfigStore"]["Software"]["Valve"]["Steam"]["apps"]
        current = apps.get(appid, {}).get("LaunchOptions", "")
        return Result(True, current or "(sin opciones de lanzamiento)", {"launch_options": current})
    except Exception as e:
        return Result(False, str(e))


def _build_wrapped_launch_options(appid: str, current: str, log_seconds: int, show_overlay: bool = True) -> str:
    """Envuelve las opciones de lanzamiento actuales con GameMode + MangoHud
    configurado para registrar FPS automáticamente en una carpeta propia por
    appid. No duplica si ya estaba envuelto. El registro de FPS ocurre igual
    tanto si se ve el overlay en pantalla como si no (show_overlay=False añade
    no_display=1, que solo oculta el HUD visual)."""
    if "gamemoderun" in current or "mangohud" in current:
        return current
    log_dir = MANGOHUD_LOGS_DIR / appid
    mangohud_conf = f"autostart_log=1,log_duration={log_seconds},output_folder={log_dir}"
    if not show_overlay:
        mangohud_conf += ",no_display=1"
    prefix = current.split("%command%")[0].strip() if "%command%" in current else ""
    parts = [f'MANGOHUD_CONFIG="{mangohud_conf}"', "gamemoderun", "mangohud"]
    if prefix:
        parts.append(prefix)
    parts.append("%command%")
    return " ".join(parts)


def _replace_launch_options_in_vdf_text(text: str, appid: str, new_value: str) -> str:
    """Reemplazo quirúrgico: localiza SOLO el bloque `"<appid>" { ... }` del
    juego (contando llaves para no confundirse con sub-bloques anidados como
    "cloud") y sustituye/inserta ahí su LaunchOptions. El resto del archivo
    (los otros ~100 juegos configurados) no se toca en absoluto."""
    key_pattern = re.compile(r'"' + re.escape(appid) + r'"\s*\r?\n\s*\{')
    m = key_pattern.search(text)
    if not m:
        raise ValueError(f"No se encontró el bloque del appid {appid} en localconfig.vdf")

    block_start = m.end() - 1  # posición de la '{' de apertura
    depth = 0
    i = block_start
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                break
        i += 1
    block_end = i  # posición de la '}' de cierre correspondiente
    block = text[block_start:block_end + 1]

    escaped_value = new_value.replace("\\", "\\\\").replace('"', '\\"')
    launch_re = re.compile(r'("LaunchOptions"\s*")([^"]*)(")')
    if launch_re.search(block):
        new_block = launch_re.sub(lambda mm: mm.group(1) + escaped_value + mm.group(3), block, count=1)
    else:
        newline_idx = block.find("\n", 1)
        indent = re.match(r"\s*", block[newline_idx + 1:]).group(0) if newline_idx != -1 else "\t\t"
        new_line = f'\n{indent}"LaunchOptions"\t\t"{escaped_value}"'
        new_block = block[:1] + new_line + block[1:]

    return text[:block_start] + new_block + text[block_end + 1:]


def apply_game_optimization(appid: str, name: str = "", log_seconds: Optional[int] = None, show_overlay: bool = True) -> Result:
    """Aplica GameMode + MangoHud (con registro de FPS) a las opciones de
    lanzamiento de este juego en Steam, y lo lanza. Hace una copia de
    seguridad completa de localconfig.vdf antes de tocar nada."""
    if is_steam_running():
        return Result(False, "Cierra Steam primero: editar su configuración mientras está abierto arriesga a que lo sobrescriba.")
    path = _find_localconfig_vdf()
    if not path:
        return Result(False, "No se encontró localconfig.vdf de Steam.")

    log_seconds = log_seconds or CONFIG["fps_log_seconds"]
    current_r = get_current_launch_options(appid)
    current = current_r.data.get("launch_options", "") if current_r.ok and current_r.data else ""

    GAMES_BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    backup_path = GAMES_BACKUPS_DIR / f"localconfig-{int(time.time())}.vdf"
    shutil.copy2(path, backup_path)

    new_value = _build_wrapped_launch_options(appid, current, log_seconds, show_overlay)
    try:
        original_text = path.read_text(encoding="utf-8", errors="ignore")
        patched_text = _replace_launch_options_in_vdf_text(original_text, appid, new_value)
        path.write_text(patched_text, encoding="utf-8")
    except Exception as e:
        return Result(False, f"No se pudo editar localconfig.vdf: {e}")

    (MANGOHUD_LOGS_DIR / appid).mkdir(parents=True, exist_ok=True)

    db = _read_games_db()
    db[appid] = {
        **db.get(appid, {}),
        "name": name or db.get(appid, {}).get("name", ""),
        "applied": True,
        "launch_options": new_value,
        "backup_file": str(backup_path),
    }
    _write_games_db(db)

    try:
        subprocess.Popen(["xdg-open", f"steam://rungameid/{appid}"])
    except Exception as e:
        return Result(True, f"Opciones aplicadas, pero no se pudo lanzar Steam automáticamente: {e}")

    return Result(True, "Optimización aplicada (GameMode + MangoHud) y juego lanzado.")


def restore_game_launch_options(appid: str) -> Result:
    db = _read_games_db()
    entry = db.get(appid)
    if not entry or not entry.get("backup_file"):
        return Result(False, "No hay copia de seguridad guardada para este juego.")
    if is_steam_running():
        return Result(False, "Cierra Steam primero para restaurar sin riesgo de que lo sobrescriba.")
    backup_path = Path(entry["backup_file"])
    if not backup_path.exists():
        return Result(False, "El archivo de copia de seguridad ya no existe.")
    path = _find_localconfig_vdf()
    if not path:
        return Result(False, "No se encontró localconfig.vdf de Steam.")
    shutil.copy2(backup_path, path)
    entry["applied"] = False
    db[appid] = entry
    _write_games_db(db)
    return Result(True, "Opciones de lanzamiento restauradas al original.")


def _parse_mangohud_csv(path: Path) -> Optional[float]:
    try:
        with open(path, newline="", errors="ignore") as f:
            rows = list(csv.reader(f))
    except Exception:
        return None
    fps_idx = None
    header_i = None
    for row_i, row in enumerate(rows):
        for col_i, col in enumerate(row):
            if col.strip().lower() == "fps":
                fps_idx, header_i = col_i, row_i
                break
        if fps_idx is not None:
            break
    if fps_idx is None:
        return None
    values = []
    for row in rows[header_i + 1:]:
        if len(row) <= fps_idx:
            continue
        try:
            values.append(float(row[fps_idx]))
        except ValueError:
            continue
    return sum(values) / len(values) if values else None


def collect_fps_sessions(appid: str) -> Result:
    log_dir = MANGOHUD_LOGS_DIR / appid
    if not log_dir.exists():
        return Result(True, "Sin sesiones registradas todavía.", {"sessions": [], "avg_fps": None})

    sessions = []
    for csv_path in sorted(log_dir.glob("*.csv")):
        avg = _parse_mangohud_csv(csv_path)
        if avg is None:
            continue
        sessions.append({"file": str(csv_path), "avg_fps": round(avg, 1), "mtime": csv_path.stat().st_mtime})

    db = _read_games_db()
    entry = db.get(appid, {})
    entry["fps_sessions"] = sessions
    db[appid] = entry
    _write_games_db(db)

    overall = round(sum(s["avg_fps"] for s in sessions) / len(sessions), 1) if sessions else None
    msg = f"{len(sessions)} sesión(es), media {overall} FPS" if sessions else "Sin sesiones registradas todavía."
    return Result(True, msg, {"sessions": sessions, "avg_fps": overall})

import os
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QFrame, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPushButton,
    QStatusBar, QTabWidget, QVBoxLayout, QWidget,
)

import core

ICON_PATH = Path(__file__).resolve().parent / "icon.png"

BG = "#0C0C16"
PANEL = "#15152A"
PANEL_ALT = "#1B1B33"
ACCENT = "#9580FF"
DANGER = "#FF6B6B"
TEXT_PRI = "#E0E0F0"
TEXT_SEC = "#8888AA"

STYLESHEET = f"""
QMainWindow, QWidget {{ background-color: {BG}; color: {TEXT_PRI}; font-size: 13px; }}

QTabWidget::pane {{ border: none; background-color: {BG}; }}
QTabBar::tab {{
    background-color: {PANEL};
    color: {TEXT_SEC};
    padding: 9px 18px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
}}
QTabBar::tab:selected {{ background-color: {PANEL_ALT}; color: {TEXT_PRI}; }}
QTabBar::tab:hover {{ color: {TEXT_PRI}; }}

QFrame#card {{
    background-color: {PANEL};
    border: 1px solid rgba(255,255,255,0.07);
    border-radius: 10px;
}}
QLabel#cardTitle {{ color: {ACCENT}; font-weight: 700; font-size: 14px; }}
QLabel#status {{ color: {TEXT_SEC}; }}
QLabel#bigStatus {{ color: {TEXT_PRI}; font-size: 15px; font-weight: 600; }}
QLabel#header {{ color: {TEXT_PRI}; font-size: 19px; font-weight: 700; }}
QLabel#subheader {{ color: {TEXT_SEC}; font-size: 12px; }}

QPushButton {{
    background-color: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 7px;
    padding: 9px 14px;
    color: {TEXT_PRI};
    text-align: left;
}}
QPushButton:hover {{ background-color: rgba(149,128,255,0.25); border-color: {ACCENT}; }}
QPushButton:pressed {{ background-color: rgba(149,128,255,0.45); }}
QPushButton:disabled {{ color: {TEXT_SEC}; background-color: rgba(255,255,255,0.02); }}

QPushButton[primary="true"] {{
    background-color: {ACCENT};
    border: none;
    color: #0C0C16;
    font-weight: 700;
    text-align: center;
}}
QPushButton[primary="true"]:hover {{ background-color: #A996FF; }}
QPushButton[primary="true"]:disabled {{ background-color: rgba(149,128,255,0.25); color: {TEXT_SEC}; }}

QPushButton[danger="true"] {{
    background-color: rgba(255,107,107,0.12);
    border: 1px solid rgba(255,107,107,0.35);
    color: {DANGER};
}}
QPushButton[danger="true"]:hover {{ background-color: rgba(255,107,107,0.28); }}

QListWidget {{
    background-color: {PANEL_ALT};
    border: 1px solid rgba(255,255,255,0.07);
    border-radius: 8px;
    padding: 4px;
}}
QListWidget::item {{ padding: 7px 6px; border-radius: 5px; }}
QListWidget::item:selected {{ background-color: rgba(149,128,255,0.3); color: {TEXT_PRI}; }}
QListWidget::item:hover {{ background-color: rgba(255,255,255,0.05); }}

QCheckBox {{ color: {TEXT_PRI}; spacing: 8px; }}

QStatusBar {{ background-color: {PANEL}; color: {TEXT_SEC}; border-top: 1px solid rgba(255,255,255,0.07); }}
"""


def notify_result(parent, r: core.Result):
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Information if r.ok else QMessageBox.Icon.Warning)
    box.setWindowTitle("gamemaint")
    box.setText(r.message)
    box.exec()
    if parent is not None and hasattr(parent, "statusBar"):
        parent.statusBar().showMessage(("✓ " if r.ok else "✗ ") + r.message, 6000)


def make_button(text, handler, *, primary=False, danger=False, tooltip=None):
    b = QPushButton(text)
    b.clicked.connect(handler)
    if primary:
        b.setProperty("primary", True)
    if danger:
        b.setProperty("danger", True)
    if tooltip:
        b.setToolTip(tooltip)
    return b


def card(title, subtitle=None):
    """Tarjeta con título — devuelve (frame, layout) para rellenar."""
    frame = QFrame()
    frame.setObjectName("card")
    v = QVBoxLayout(frame)
    v.setContentsMargins(16, 14, 16, 16)
    v.setSpacing(10)
    title_lbl = QLabel(title)
    title_lbl.setObjectName("cardTitle")
    v.addWidget(title_lbl)
    if subtitle:
        sub_lbl = QLabel(subtitle)
        sub_lbl.setObjectName("status")
        sub_lbl.setWordWrap(True)
        v.addWidget(sub_lbl)
    return frame, v


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("gamemaint")
        self.setWindowIcon(QIcon(str(ICON_PATH)))
        self.resize(560, 640)
        self.setMinimumWidth(480)
        self._gamemode_active = False
        self._build_ui()
        self._refresh_gamemode_status()
        self.statusBar().showMessage("Listo.", 3000)

    # ── construcción ─────────────────────────────────────────────────

    def _build_ui(self):
        root = QWidget()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self._build_header())

        tabs = QTabWidget()
        tabs.addTab(self._build_cleanup_tab(), "🧹 Limpieza")
        tabs.addTab(self._build_update_tab(), "🔄 Actualizaciones")
        tabs.addTab(self._build_gaming_tab(), "🎮 Gaming")
        root_layout.addWidget(tabs)

        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar())

    def _build_header(self):
        header = QWidget()
        h = QHBoxLayout(header)
        h.setContentsMargins(18, 16, 18, 12)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(QIcon(str(ICON_PATH)).pixmap(36, 36))
        h.addWidget(icon_lbl)
        text_col = QVBoxLayout()
        text_col.setSpacing(0)
        title = QLabel("gamemaint")
        title.setObjectName("header")
        text_col.addWidget(title)
        subtitle = QLabel("Limpieza, actualizaciones y modo gaming")
        subtitle.setObjectName("subheader")
        text_col.addWidget(subtitle)
        h.addLayout(text_col)
        h.addStretch()
        return header

    def _tab_container(self):
        """Contenedor con scroll-friendly padding para el contenido de una pestaña."""
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)
        return w, layout

    def _build_cleanup_tab(self):
        w, layout = self._tab_container()
        frame, v = card("Estado del sistema")
        self.cache_label = QLabel()
        self.cache_label.setObjectName("bigStatus")
        self._refresh_cache_size()
        v.addWidget(self.cache_label)
        layout.addWidget(frame)

        frame, v = card("Acciones")
        v.addWidget(make_button(
            "🗑️  Recortar cache de pacman", self.on_trim_cache,
            tooltip="paccache -rk2 · pide privilegios (pkexec)",
        ))
        v.addWidget(make_button(
            "📦  Ver / eliminar paquetes huérfanos", self.on_orphans,
            tooltip="Muestra la lista y pide confirmación antes de eliminar · pide privilegios",
        ))
        v.addWidget(make_button(
            "🖼️  Vaciar caché de miniaturas", lambda: self._run(core.clean_thumbnail_cache),
        ))
        v.addWidget(make_button(
            "🧹  Vaciar papelera", lambda: self._run(core.empty_trash),
        ))
        v.addWidget(make_button(
            "📜  Vacuum del journal (7 días)", self.on_vacuum_journal,
            tooltip="journalctl --vacuum-time=7d · pide privilegios",
        ))
        v.addWidget(make_button(
            "📱  Limpiar flatpaks sin usar", self.on_flatpak_cleanup,
        ))
        layout.addWidget(frame)
        layout.addStretch()
        return w

    def _build_update_tab(self):
        w, layout = self._tab_container()
        frame, v = card(
            "Actualizar sistema",
            "Abre una terminal interactiva (pacman + AUR + flatpak) para que revises "
            "y confirmes tú — nada se actualiza desatendido en segundo plano.",
        )
        v.addWidget(make_button("🔄  Actualizar sistema", self.on_update, primary=True))
        layout.addWidget(frame)
        layout.addStretch()
        return w

    def _build_gaming_tab(self):
        w, layout = self._tab_container()

        frame, v = card("Modo Gaming")
        self.gaming_status = QLabel()
        self.gaming_status.setObjectName("bigStatus")
        v.addWidget(self.gaming_status)
        note = QLabel("Rendimiento de CPU/GPU al máximo mientras esté activo, reversible al desactivar.")
        note.setObjectName("status")
        note.setWordWrap(True)
        v.addWidget(note)
        self.gaming_btn = QPushButton()
        self.gaming_btn.setProperty("primary", True)
        self.gaming_btn.clicked.connect(self.on_gaming_toggle)
        v.addWidget(self.gaming_btn)
        layout.addWidget(frame)

        frame, v = card("Juegos", "Detectados en tu biblioteca de Steam.")
        self.games_list = QListWidget()
        self.games_list.setMinimumHeight(160)
        self.games_list.currentItemChanged.connect(self._on_game_selected)
        v.addWidget(self.games_list)

        self.game_details = QLabel("Selecciona un juego de la lista.")
        self.game_details.setObjectName("status")
        self.game_details.setWordWrap(True)
        v.addWidget(self.game_details)

        self.overlay_checkbox = QCheckBox("Mostrar overlay de MangoHud en pantalla")
        self.overlay_checkbox.setChecked(True)
        v.addWidget(self.overlay_checkbox)

        self.apply_game_btn = make_button(
            "▶️  Aplicar optimización y jugar", self.on_apply_game, primary=True,
            tooltip="GameMode + MangoHud, y lanza el juego · requiere Steam cerrado",
        )
        self.apply_game_btn.setEnabled(False)
        v.addWidget(self.apply_game_btn)

        row = QHBoxLayout()
        self.restore_game_btn = make_button("↩️  Restaurar original", self.on_restore_game)
        self.restore_game_btn.setEnabled(False)
        row.addWidget(self.restore_game_btn)
        kill_steam_btn = make_button(
            "⏹️  Cerrar Steam", self.on_kill_steam, danger=True,
            tooltip="Cierre limpio si es posible, forzado si no responde",
        )
        row.addWidget(kill_steam_btn)
        v.addLayout(row)

        self._refresh_games_list()
        layout.addWidget(frame)
        layout.addStretch()
        return w

    # ── helpers ──────────────────────────────────────────────────────

    def _run(self, fn, *args):
        r = fn(*args)
        notify_result(self, r)
        self._refresh_cache_size()
        return r

    def _refresh_cache_size(self):
        r = core.get_pacman_cache_size()
        self.cache_label.setText(f"Cache de pacman: {r.message}")

    def _refresh_gamemode_status(self):
        if not core.is_gamemode_installed():
            self.gaming_status.setText("GameMode no está instalado")
            self.gaming_btn.setText("Instalar GameMode")
            return
        q = core.gamemode_query(os.getpid())
        self._gamemode_active = bool(q.ok and q.data and q.data.get("status") in (1, 2))
        self.gaming_status.setText("🟢 Activo" if self._gamemode_active else "⚪ Inactivo")
        self.gaming_btn.setText("Desactivar" if self._gamemode_active else "Activar")

    def _refresh_games_list(self):
        self.games_list.clear()
        r = core.scan_installed_games()
        for g in (r.data.get("games", []) if r.data else []):
            fps = core.collect_fps_sessions(g["appid"])
            avg = fps.data.get("avg_fps") if fps.data else None
            label = f"{g['name']}" + (f"   ·   {avg} FPS de media" if avg else "")
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, g)
            self.games_list.addItem(item)

    def _selected_game(self):
        item = self.games_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    # ── handlers ─────────────────────────────────────────────────────

    def on_trim_cache(self):
        self._run(core.trim_pacman_cache, "pkexec")

    def on_orphans(self):
        r = core.list_orphans()
        pkgs = r.data.get("packages", []) if r.data else []
        if not pkgs:
            notify_result(self, r)
            return
        lines = "\n".join(f"  {p['name']}  ({p['size']}, instalado {p['date']})" for p in pkgs)
        confirm = QMessageBox.question(
            self, "gamemaint",
            f"{len(pkgs)} paquete(s) huérfano(s):\n\n{lines}\n\n¿Eliminar todos?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self._run(core.remove_orphans, [p["name"] for p in pkgs], "pkexec")

    def on_vacuum_journal(self):
        self._run(core.vacuum_journal, "pkexec")

    def on_flatpak_cleanup(self):
        r1 = core.flatpak_cleanup_user()
        r2 = core.flatpak_cleanup_system()
        notify_result(self, core.Result(r1.ok and r2.ok, f"{r1.message}\n{r2.message}"))

    def on_update(self):
        r = core.launch_update_terminal()
        notify_result(self, r)

    def on_gaming_toggle(self):
        if not core.is_gamemode_installed():
            confirm = QMessageBox.question(
                self, "gamemaint", "GameMode no está instalado. ¿Instalarlo ahora?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if confirm == QMessageBox.StandardButton.Yes:
                self._run(core.install_gamemode, "pkexec")
                self._refresh_gamemode_status()
            return
        if self._gamemode_active:
            r = core.gamemode_unregister(os.getpid())
        else:
            r = core.gamemode_register(os.getpid())
        notify_result(self, r)
        self._refresh_gamemode_status()

    def _on_game_selected(self, current, _previous):
        game = current.data(Qt.ItemDataRole.UserRole) if current else None
        if not game:
            self.apply_game_btn.setEnabled(False)
            self.restore_game_btn.setEnabled(False)
            self.game_details.setText("Selecciona un juego de la lista.")
            return
        appid = game["appid"]
        opts = core.get_current_launch_options(appid)
        fps = core.collect_fps_sessions(appid)
        fps_txt = f"{fps.data['avg_fps']} FPS de media ({len(fps.data['sessions'])} sesión(es))" if fps.data and fps.data.get("avg_fps") else "sin datos de FPS todavía"
        self.game_details.setText(
            f"Opciones de lanzamiento actuales: {opts.message}\n{fps_txt}"
        )
        self.apply_game_btn.setEnabled(True)
        self.restore_game_btn.setEnabled(True)

    def on_apply_game(self):
        game = self._selected_game()
        if not game:
            return
        confirm = QMessageBox.question(
            self, "gamemaint",
            f"Se aplicará GameMode + MangoHud (con registro de FPS) a las opciones de "
            f"lanzamiento de «{game['name']}» en Steam, y se lanzará el juego.\n\n"
            f"Steam debe estar cerrado ahora mismo — si está abierto, la operación se cancelará.\n\n"
            f"¿Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        r = core.apply_game_optimization(
            game["appid"], game["name"],
            show_overlay=self.overlay_checkbox.isChecked(),
        )
        notify_result(self, r)
        self._refresh_games_list()
        self._on_game_selected(self.games_list.currentItem(), None)

    def on_restore_game(self):
        game = self._selected_game()
        if not game:
            return
        confirm = QMessageBox.question(
            self, "gamemaint",
            f"¿Restaurar las opciones de lanzamiento originales de «{game['name']}»?\n\n"
            f"Steam debe estar cerrado ahora mismo.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        r = core.restore_game_launch_options(game["appid"])
        notify_result(self, r)
        self._on_game_selected(self.games_list.currentItem(), None)

    def on_kill_steam(self):
        if not core.is_steam_running():
            notify_result(self, core.Result(True, "Steam ya está cerrado."))
            return
        confirm = QMessageBox.question(
            self, "gamemaint",
            "Esto cerrará Steam (y cualquier juego que tengas abierto a través de él ahora mismo).\n\n¿Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        notify_result(self, core.kill_steam())

    def closeEvent(self, event):
        if self._gamemode_active:
            core.gamemode_unregister(os.getpid())
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setDesktopFileName("gamemaint")
    app.setWindowIcon(QIcon(str(ICON_PATH)))
    app.setStyleSheet(STYLESHEET)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

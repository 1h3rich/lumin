import os
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon, QPalette
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QGroupBox, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QVBoxLayout,
    QWidget,
)

import core

ICON_PATH = Path(__file__).resolve().parent / "icon.png"

BG = "#0C0C16"
PANEL = "#15152A"
ACCENT = "#9580FF"
TEXT_PRI = "#E0E0F0"
TEXT_SEC = "#7070A0"

STYLESHEET = f"""
QMainWindow, QWidget {{ background-color: {BG}; color: {TEXT_PRI}; font-size: 13px; }}
QGroupBox {{
    background-color: {PANEL};
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 8px;
    margin-top: 14px;
    padding-top: 10px;
    font-weight: bold;
    color: {TEXT_SEC};
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
QPushButton {{
    background-color: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 6px;
    padding: 8px 12px;
    color: {TEXT_PRI};
}}
QPushButton:hover {{ background-color: rgba(149,128,255,0.25); border-color: {ACCENT}; }}
QPushButton:pressed {{ background-color: rgba(149,128,255,0.45); }}
QLabel#status {{ color: {TEXT_SEC}; }}
"""


def notify_result(parent, r: core.Result):
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Information if r.ok else QMessageBox.Icon.Warning)
    box.setWindowTitle("gamemaint")
    box.setText(r.message)
    box.exec()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("gamemaint")
        self.setWindowIcon(QIcon(str(ICON_PATH)))
        self.setMinimumWidth(420)
        self._gamemode_active = False
        self._build_ui()
        self._refresh_gamemode_status()

    def _build_ui(self):
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setSpacing(14)
        layout.setContentsMargins(16, 16, 16, 16)

        layout.addWidget(self._build_cleanup_group())
        layout.addWidget(self._build_update_group())
        layout.addWidget(self._build_gaming_group())
        layout.addWidget(self._build_games_group())

        self.setCentralWidget(root)

    def _build_cleanup_group(self):
        box = QGroupBox("Limpieza del sistema")
        v = QVBoxLayout(box)

        self.cache_label = QLabel()
        self.cache_label.setObjectName("status")
        self._refresh_cache_size()
        v.addWidget(self.cache_label)

        def btn(text, handler):
            b = QPushButton(text)
            b.clicked.connect(handler)
            v.addWidget(b)
            return b

        btn("Recortar cache de pacman", self.on_trim_cache)
        btn("Ver / eliminar paquetes huérfanos", self.on_orphans)
        btn("Vaciar caché de miniaturas", lambda: self._run(core.clean_thumbnail_cache))
        btn("Vaciar papelera", lambda: self._run(core.empty_trash))
        btn("Vacuum del journal (7 días)", self.on_vacuum_journal)
        btn("Limpiar flatpaks sin usar", self.on_flatpak_cleanup)
        return box

    def _build_update_group(self):
        box = QGroupBox("Actualizaciones")
        v = QVBoxLayout(box)
        info = QLabel("Abre una terminal para revisar/confirmar (pacman + AUR + flatpak).")
        info.setObjectName("status")
        info.setWordWrap(True)
        v.addWidget(info)
        b = QPushButton("Actualizar sistema")
        b.clicked.connect(self.on_update)
        v.addWidget(b)
        return box

    def _build_gaming_group(self):
        box = QGroupBox("Modo Gaming")
        v = QVBoxLayout(box)
        self.gaming_status = QLabel()
        self.gaming_status.setObjectName("status")
        v.addWidget(self.gaming_status)
        self.gaming_btn = QPushButton()
        self.gaming_btn.clicked.connect(self.on_gaming_toggle)
        v.addWidget(self.gaming_btn)
        return box

    def _build_games_group(self):
        box = QGroupBox("Juegos")
        v = QVBoxLayout(box)

        self.games_list = QListWidget()
        self.games_list.setMaximumHeight(140)
        self.games_list.currentItemChanged.connect(self._on_game_selected)
        v.addWidget(self.games_list)

        self.game_details = QLabel("Selecciona un juego.")
        self.game_details.setObjectName("status")
        self.game_details.setWordWrap(True)
        v.addWidget(self.game_details)

        self.overlay_checkbox = QCheckBox("Mostrar overlay de MangoHud en pantalla")
        self.overlay_checkbox.setChecked(True)
        v.addWidget(self.overlay_checkbox)

        row = QHBoxLayout()
        self.apply_game_btn = QPushButton("Aplicar optimización y jugar")
        self.apply_game_btn.clicked.connect(self.on_apply_game)
        self.apply_game_btn.setEnabled(False)
        row.addWidget(self.apply_game_btn)
        self.restore_game_btn = QPushButton("Restaurar original")
        self.restore_game_btn.clicked.connect(self.on_restore_game)
        self.restore_game_btn.setEnabled(False)
        row.addWidget(self.restore_game_btn)
        v.addLayout(row)

        kill_steam_btn = QPushButton("Cerrar Steam")
        kill_steam_btn.clicked.connect(self.on_kill_steam)
        v.addWidget(kill_steam_btn)

        self._refresh_games_list()
        return box

    # ── helpers ──────────────────────────────────────────────────────

    def _run(self, fn, *args):
        r = fn(*args)
        notify_result(self, r)
        self._refresh_cache_size()
        return r

    def _refresh_cache_size(self):
        r = core.get_pacman_cache_size()
        self.cache_label.setText(f"Cache de pacman actual: {r.message}")

    def _refresh_gamemode_status(self):
        if not core.is_gamemode_installed():
            self.gaming_status.setText("GameMode no está instalado.")
            self.gaming_btn.setText("Instalar GameMode")
            return
        q = core.gamemode_query(os.getpid())
        self._gamemode_active = bool(q.ok and q.data and q.data.get("status") in (1, 2))
        self.gaming_status.setText("Estado: ACTIVO" if self._gamemode_active else "Estado: inactivo")
        self.gaming_btn.setText("Desactivar" if self._gamemode_active else "Activar")

    def _refresh_games_list(self):
        self.games_list.clear()
        r = core.scan_installed_games()
        for g in (r.data.get("games", []) if r.data else []):
            item = QListWidgetItem(g["name"])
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
            self.game_details.setText("Selecciona un juego.")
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

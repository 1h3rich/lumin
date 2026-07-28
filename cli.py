#!/usr/bin/env python3
"""Menú interactivo de gamemaint: limpieza, actualizaciones y modo gaming."""
import sys

import core


def pause():
    input("\nPulsa Enter para continuar...")


def show_result(r: core.Result):
    print(("✓ " if r.ok else "✗ ") + r.message)


def menu_limpieza():
    while True:
        cache = core.get_pacman_cache_size()
        print("\n── Limpieza del sistema ──────────────")
        print(f"  Cache de pacman actual: {cache.message}")
        print("  1) Recortar cache de pacman (sudo)")
        print("  2) Ver/eliminar paquetes huérfanos (sudo)")
        print("  3) Vaciar caché de miniaturas")
        print("  4) Vaciar papelera")
        print("  5) Vacuum del journal, 7 días (sudo)")
        print("  6) Limpiar flatpaks sin usar")
        print("  0) Volver")
        choice = input("> ").strip()

        if choice == "1":
            show_result(core.trim_pacman_cache("sudo"))
        elif choice == "2":
            orphans = core.list_orphans()
            pkgs = orphans.data.get("packages", []) if orphans.data else []
            if not pkgs:
                print("No hay paquetes huérfanos.")
            else:
                print(f"\n{len(pkgs)} paquete(s) huérfano(s):")
                for p in pkgs:
                    print(f"  - {p['name']}  ({p['size']}, instalado {p['date']})")
                if input("¿Eliminar TODOS los de arriba? [s/N] ").strip().lower() == "s":
                    show_result(core.remove_orphans([p["name"] for p in pkgs], "sudo"))
        elif choice == "3":
            show_result(core.clean_thumbnail_cache())
        elif choice == "4":
            show_result(core.empty_trash())
        elif choice == "5":
            show_result(core.vacuum_journal("sudo"))
        elif choice == "6":
            show_result(core.flatpak_cleanup_user())
            show_result(core.flatpak_cleanup_system())
        elif choice == "0":
            return
        else:
            print("Opción no válida.")
        if choice in "123456":
            pause()


def menu_gaming():
    while True:
        status = core.gamemode_cli_status()
        active = status.data.get("active") if status.data else False
        print("\n── Modo Gaming ────────────────────────")
        print(f"  Estado actual: {'ACTIVO' if active else 'inactivo'}")
        if not core.is_gamemode_installed():
            print("  GameMode no está instalado.")
            print("  1) Instalar GameMode (sudo)")
            print("  0) Volver")
            choice = input("> ").strip()
            if choice == "1":
                show_result(core.install_gamemode("sudo"))
                pause()
                continue
            return
        print("  1) Activar" if not active else "  1) Desactivar")
        print("  2) Juegos (detección, FPS, enfocar optimización)")
        print("  0) Volver")
        choice = input("> ").strip()
        if choice == "1":
            if active:
                show_result(core.gamemode_toggle_off_cli())
            else:
                show_result(core.gamemode_toggle_on_cli())
            pause()
        elif choice == "2":
            menu_juegos()
        elif choice == "0":
            return
        else:
            print("Opción no válida.")


def menu_juegos():
    while True:
        games = core.scan_installed_games()
        lista = games.data.get("games", []) if games.data else []
        print("\n── Juegos ─────────────────────────────")
        if not lista:
            print("  No se detectaron juegos.")
            input("\nPulsa Enter para volver...")
            return
        for i, g in enumerate(lista, 1):
            print(f"  {i}) {g['name']}")
        print("  c) Cerrar Steam")
        print("  0) Volver")
        choice = input("> ").strip()
        if choice == "0":
            return
        if choice.lower() == "c":
            if not core.is_steam_running():
                print("Steam ya está cerrado.")
            elif input("Esto cerrará Steam y cualquier juego abierto ahora mismo. ¿Continuar? [s/N] ").strip().lower() == "s":
                show_result(core.kill_steam())
            pause()
            continue
        if not choice.isdigit() or not (1 <= int(choice) <= len(lista)):
            print("Opción no válida.")
            continue
        game = lista[int(choice) - 1]
        menu_juego_detalle(game)


def menu_juego_detalle(game):
    appid, name = game["appid"], game["name"]
    while True:
        opts = core.get_current_launch_options(appid)
        fps = core.collect_fps_sessions(appid)
        print(f"\n── {name} ─────────────────────────────")
        print(f"  Opciones de lanzamiento actuales: {opts.message}")
        if fps.data and fps.data.get("avg_fps"):
            print(f"  FPS: {fps.data['avg_fps']} de media ({len(fps.data['sessions'])} sesión(es))")
        else:
            print("  FPS: sin datos todavía")
        print("  1) Aplicar optimización (GameMode+MangoHud) y jugar")
        print("  2) Restaurar opciones originales")
        print("  0) Volver")
        choice = input("> ").strip()
        if choice == "1":
            print(f"\nSe aplicará GameMode + MangoHud a «{name}» y se lanzará.")
            print("Steam debe estar cerrado ahora mismo, si no la operación se cancelará.")
            if input("¿Continuar? [s/N] ").strip().lower() == "s":
                show_overlay = input("¿Mostrar overlay de MangoHud en pantalla? [S/n] ").strip().lower() != "n"
                show_result(core.apply_game_optimization(appid, name, show_overlay=show_overlay))
                pause()
        elif choice == "2":
            if input(f"¿Restaurar opciones originales de «{name}»? [s/N] ").strip().lower() == "s":
                show_result(core.restore_game_launch_options(appid))
                pause()
        elif choice == "0":
            return
        else:
            print("Opción no válida.")


def main():
    while True:
        print("\n═══ gamemaint ═══════════════════════")
        print("  1) Limpieza del sistema")
        print("  2) Actualizar sistema (pacman + AUR + flatpak)")
        print("  3) Modo Gaming")
        print("  0) Salir")
        choice = input("> ").strip()

        if choice == "1":
            menu_limpieza()
        elif choice == "2":
            show_result(core.run_update_cli())
            pause()
        elif choice == "3":
            menu_gaming()
        elif choice == "0":
            # Si el modo gaming quedó activo, no lo tocamos: es intencional
            # que persista aunque cierres el menú (sigue el proceso centinela).
            sys.exit(0)
        else:
            print("Opción no válida.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
        sys.exit(0)

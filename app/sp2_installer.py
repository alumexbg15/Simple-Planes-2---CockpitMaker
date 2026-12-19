"""Detección e instalación automática del plugin BepInEx 6 + NethTelemetry en SimplePlanes 2."""

import os
import re
import shutil
import string
import subprocess

from app.paths import get_resource_path

DEFAULT_SP2_DIR = r"C:\SteamLibrary\steamapps\common\SimplePlanes 2"

OLD_BEPINEX5_FILES = [
    "BepInEx.dll",
    "BepInEx.xml",
    "BepInEx.Harmony.dll",
    "BepInEx.Harmony.xml",
    "BepInEx.Preloader.dll",
    "BepInEx.Preloader.xml",
    "0Harmony20.dll",
    "HarmonyXInterop.dll",
]


def is_valid_sp2_dir(path: str) -> bool:
    """Verifica si una carpeta contiene SimplePlanes 2.exe."""
    return bool(path) and os.path.isfile(os.path.join(path, "SimplePlanes 2.exe"))


def _get_steam_library_paths() -> list[str]:
    """Busca carpetas de biblioteca de Steam en el registro y en libraryfolders.vdf."""
    steam_roots = []
    try:
        import winreg

        for hive, subkey, val_name in [
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ]:
            try:
                with winreg.OpenKey(hive, subkey) as k:
                    val, _ = winreg.QueryValueEx(k, val_name)
                    if val and os.path.isdir(val):
                        steam_roots.append(os.path.normpath(val))
            except OSError:
                pass
    except ImportError:
        pass

    libraries = list(steam_roots)
    for root in steam_roots:
        vdf_path = os.path.join(root, "steamapps", "libraryfolders.vdf")
        if os.path.isfile(vdf_path):
            try:
                with open(vdf_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                for match in re.findall(r'"path"\s+"([^"]+)"', content):
                    clean = os.path.normpath(match.replace("\\\\", "\\"))
                    if os.path.isdir(clean) and clean not in libraries:
                        libraries.append(clean)
            except OSError:
                pass
    return libraries


def find_simpleplanes2(c_only: bool = False) -> str | None:
    """Detecta automáticamente la carpeta de instalación de SimplePlanes 2.

    Si c_only=True, solo busca en la unidad C: (usado para el valor inicial).
    """
    candidates = [
        r"C:\SteamLibrary\steamapps\common\SimplePlanes 2",
        r"C:\Program Files (x86)\Steam\steamapps\common\SimplePlanes 2",
        r"C:\Program Files\Steam\steamapps\common\SimplePlanes 2",
        r"C:\Steam\steamapps\common\SimplePlanes 2",
        r"C:\Games\SimplePlanes 2",
    ]
    if not c_only:
        for lib in _get_steam_library_paths():
            candidates.append(os.path.join(lib, "steamapps", "common", "SimplePlanes 2"))

        for letter in string.ascii_uppercase:
            if letter == "C":
                continue
            drive = f"{letter}:\\"
            if os.path.exists(drive):
                candidates.extend([
                    os.path.join(drive, "SteamLibrary", "steamapps", "common", "SimplePlanes 2"),
                    os.path.join(drive, "Program Files (x86)", "Steam", "steamapps", "common", "SimplePlanes 2"),
                    os.path.join(drive, "Program Files", "Steam", "steamapps", "common", "SimplePlanes 2"),
                    os.path.join(drive, "Steam", "steamapps", "common", "SimplePlanes 2"),
                    os.path.join(drive, "Games", "SimplePlanes 2"),
                ])

    seen = set()
    for path in candidates:
        norm = os.path.normcase(os.path.abspath(path))
        if norm in seen:
            continue
        seen.add(norm)
        if is_valid_sp2_dir(path):
            return path
    return None


def is_sp2_running() -> bool:
    """Comprueba si SimplePlanes 2.exe está ejecutándose actualmente."""
    try:
        res = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq SimplePlanes 2.exe", "/NH"],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return "SimplePlanes 2.exe" in res.stdout
    except Exception:
        return False


def get_plugin_status(game_dir: str | None) -> dict:
    """Devuelve el estado detallado del plugin en la ruta del juego."""
    if not game_dir or not is_valid_sp2_dir(game_dir):
        return {
            "game_found": False,
            "installed": False,
            "message": "No se ha encontrado SimplePlanes 2. Selecciona la carpeta manualmente.",
        }

    dll_ok = os.path.isfile(os.path.join(game_dir, "BepInEx", "plugins", "NethTelemetry.dll"))
    doorstop_ok = os.path.isfile(os.path.join(game_dir, "doorstop_config.ini"))
    winhttp_ok = os.path.isfile(os.path.join(game_dir, "winhttp.dll"))
    installed = dll_ok and doorstop_ok and winhttp_ok
    return {
        "game_found": True,
        "installed": installed,
        "message": (
            "Plugin NethTelemetry + BepInEx 6 instalado y listo."
            if installed
            else "SimplePlanes 2 detectado, pero falta instalar el plugin de telemetría."
        ),
    }


def install_sp2_plugin(game_dir: str) -> tuple[bool, str]:
    """Instala BepInEx 6 + NethTelemetry.dll en la carpeta de SimplePlanes 2."""
    if not is_valid_sp2_dir(game_dir):
        return False, "La ruta seleccionada no contiene 'SimplePlanes 2.exe'."

    if is_sp2_running():
        return False, "SimplePlanes 2 está abierto. Ciérralo antes de instalar el plugin."

    plugin_src = get_resource_path("GamePlugin")
    if not os.path.isdir(plugin_src):
        return False, f"No se encontró la carpeta de recursos GamePlugin en: {plugin_src}"

    try:
        core_dir = os.path.join(game_dir, "BepInEx", "core")
        for fname in OLD_BEPINEX5_FILES:
            old_path = os.path.join(core_dir, fname)
            if os.path.isfile(old_path):
                os.remove(old_path)

        for root, dirs, files in os.walk(plugin_src):
            rel = os.path.relpath(root, plugin_src)
            dst_root = game_dir if rel == "." else os.path.join(game_dir, rel)
            os.makedirs(dst_root, exist_ok=True)
            for fname in files:
                shutil.copy2(os.path.join(root, fname), os.path.join(dst_root, fname))

        status = get_plugin_status(game_dir)
        if status["installed"]:
            return True, "Plugin NethTelemetry + BepInEx 6 instalado correctamente en SimplePlanes 2."
        return False, "La copia finalizó pero faltan archivos de verificación del plugin."
    except Exception as e:
        return False, f"Error instalando plugin: {e}"


def uninstall_sp2_plugin(game_dir: str) -> tuple[bool, str]:
    """Elimina NethTelemetry.dll de SimplePlanes 2."""
    if not is_valid_sp2_dir(game_dir):
        return False, "Ruta de juego inválida."
    if is_sp2_running():
        return False, "Cierra SimplePlanes 2 antes de desinstalar el plugin."
    try:
        dll_path = os.path.join(game_dir, "BepInEx", "plugins", "NethTelemetry.dll")
        if os.path.isfile(dll_path):
            os.remove(dll_path)
        return True, "Plugin NethTelemetry.dll eliminado del juego."
    except Exception as e:
        return False, f"Error desinstalando plugin: {e}"

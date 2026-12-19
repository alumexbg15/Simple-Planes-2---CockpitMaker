"""Resolución unificada de rutas para modo desarrollo, portátil (--onefile) e instalado."""

import os
import shutil
import sys

from app import APP_SHORT_NAME


def get_bundle_dir() -> str:
    """Devuelve la carpeta donde viven los recursos empaquetados (solo lectura)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_exe_dir() -> str:
    """Devuelve la carpeta del ejecutable o raíz del proyecto."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _is_dir_writable(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".write_test.tmp")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


_DATA_DIR_CACHE: str | None = None


def get_data_dir() -> str:
    """Devuelve la carpeta escribible para configuraciones, perfiles y compilación.

    En modo portátil (carpeta escribible junto al .exe) guarda junto al ejecutable
    para mantener compatibilidad directa. Si se instaló en Program Files u otra
    ruta protegida, usa %LOCALAPPDATA%\\Ecosistema_ButtonBox_SP2.
    """
    global _DATA_DIR_CACHE
    env_data = os.environ.get("SP2_COCKPITMAKER_DATA_DIR")
    if env_data and _is_dir_writable(env_data):
        return env_data

    if _DATA_DIR_CACHE:
        return _DATA_DIR_CACHE

    exe_dir = get_exe_dir()
    norm = os.path.normcase(os.path.abspath(exe_dir))
    in_program_files = (
        "\\program files\\" in norm
        or "\\program files (x86)\\" in norm
        or "\\windows\\" in norm
    )

    if not in_program_files and _is_dir_writable(exe_dir):
        _DATA_DIR_CACHE = exe_dir
    else:
        local_app = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        _DATA_DIR_CACHE = os.path.join(local_app, APP_SHORT_NAME)
        os.makedirs(_DATA_DIR_CACHE, exist_ok=True)
    return _DATA_DIR_CACHE


def get_resource_path(*parts: str) -> str:
    """Busca un recurso en SP2_COCKPITMAKER_RESOURCE_DIR, bundle_dir y exe_dir."""
    env_res = os.environ.get("SP2_COCKPITMAKER_RESOURCE_DIR")
    if env_res:
        p_env = os.path.join(env_res, *parts)
        if os.path.exists(p_env):
            return p_env
    p_bundle = os.path.join(get_bundle_dir(), *parts)
    if os.path.exists(p_bundle):
        return p_bundle
    return os.path.join(get_exe_dir(), *parts)


def get_arduino_cli_path() -> str:
    """Devuelve la ruta al ejecutable arduino-cli.exe si existe."""
    candidates = [
        get_resource_path("bin", "arduino-cli.exe"),
        get_resource_path("arduino-cli.exe"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return "arduino-cli"


def _copy_missing_tree(src_dir: str, dst_dir: str) -> None:
    if not os.path.isdir(src_dir):
        return
    os.makedirs(dst_dir, exist_ok=True)
    for name in os.listdir(src_dir):
        src = os.path.join(src_dir, name)
        dst = os.path.join(dst_dir, name)
        if os.path.isdir(src):
            _copy_missing_tree(src, dst)
        elif not os.path.exists(dst):
            shutil.copy2(src, dst)


def seed_initial_user_data() -> None:
    """Copia perfiles, circuitos y config por defecto al directorio de datos si faltan."""
    data_dir = get_data_dir()
    bundle_dir = get_bundle_dir()

    os.makedirs(os.path.join(data_dir, "perfiles"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, "profiles"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, "firmware_buttonbox", "perfiles_circuitos"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, "build_sketches"), exist_ok=True)

    # Si data_dir difiere de bundle_dir (ej. modo --onefile o instalado en ruta protegida),
    # copiar presets incluidos sin sobrescribir cambios del usuario.
    if os.path.normcase(os.path.abspath(data_dir)) != os.path.normcase(os.path.abspath(bundle_dir)):
        _copy_missing_tree(os.path.join(bundle_dir, "perfiles"), os.path.join(data_dir, "perfiles"))
        _copy_missing_tree(os.path.join(bundle_dir, "profiles"), os.path.join(data_dir, "profiles"))
        _copy_missing_tree(
            os.path.join(bundle_dir, "firmware_buttonbox", "perfiles_circuitos"),
            os.path.join(data_dir, "firmware_buttonbox", "perfiles_circuitos"),
        )
        cfg_dst = os.path.join(data_dir, "config.json")
        cfg_src = os.path.join(bundle_dir, "config_telemetria_default.json")
        if not os.path.exists(cfg_dst) and os.path.exists(cfg_src):
            shutil.copy2(cfg_src, cfg_dst)

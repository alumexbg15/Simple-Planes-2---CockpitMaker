"""Script de compilación completo: genera ejecutable portátil e instalador de Windows."""

import os
import shutil
import subprocess
import sys
import zipfile


def run(cmd: list[str]) -> None:
    print(">>", " ".join(cmd), flush=True)
    res = subprocess.run(cmd)
    if res.returncode != 0:
        sys.exit(res.returncode)


def make_payload_zip(src_dir: str, out_zip: str) -> None:
    os.makedirs(os.path.dirname(out_zip), exist_ok=True)
    if os.path.isfile(out_zip):
        os.remove(out_zip)
    print(f"Empaquetando {src_dir} -> {out_zip}...", flush=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, _, files in os.walk(src_dir):
            for fname in files:
                full = os.path.join(root, fname)
                rel = os.path.relpath(full, src_dir)
                zf.write(full, rel)


def main():
    py = sys.executable
    run([py, "-m", "PyInstaller", "--noconfirm", "--clean", "sp2_cockpitmaker_onedir.spec"])
    make_payload_zip(os.path.join("dist", "SP2_CockpitMaker"), os.path.join("build", "payload.zip"))
    run([py, "-m", "PyInstaller", "--noconfirm", "--clean", "installer.spec"])
    run([py, "-m", "PyInstaller", "--noconfirm", "--clean", "sp2_cockpitmaker_portable.spec"])
    print("\n=== COMPILACIÓN COMPLETADA ===")
    for path in [
        os.path.join("dist", "Instalador_SP2_CockpitMaker.exe"),
        os.path.join("dist", "SP2_CockpitMaker_Portable.exe"),
        os.path.join("dist", "SP2_CockpitMaker", "SP2_CockpitMaker.exe"),
    ]:
        if os.path.isfile(path):
            mb = os.path.getsize(path) / (1024 * 1024)
            print(f"  [OK] {path} ({mb:.1f} MB)")

    # Sincronizar automáticamente la instalación final en C:\SP2_CockpitMaker (respetando config y perfiles)
    installed_dir = r"C:\SP2_CockpitMaker"
    if os.path.isdir(installed_dir):
        try:
            shutil.copy2(
                os.path.join("dist", "SP2_CockpitMaker", "SP2_CockpitMaker.exe"),
                os.path.join(installed_dir, "SP2_CockpitMaker.exe"),
            )
            shutil.copytree(
                os.path.join("dist", "SP2_CockpitMaker", "_internal"),
                os.path.join(installed_dir, "_internal"),
                dirs_exist_ok=True,
            )
            print(f"  [SYNC] Actualizado directamente {installed_dir}\\SP2_CockpitMaker.exe")
        except Exception as ex:
            print(f"  [WARN] No se pudo sincronizar {installed_dir} (¿app abierta o sandbox?): {ex}")

    # Sincronizar también la carpeta C:\Users\daniel\Desktop\SP2_CockpitMaker si existe
    desktop_sp2 = os.path.join(os.path.expanduser("~"), "Desktop", "SP2_CockpitMaker")
    if os.path.isdir(desktop_sp2):
        try:
            for folder in ("app", "firmware_presets", "sketches_telemetria", "GamePlugin", "docs"):
                if os.path.isdir(folder):
                    shutil.copytree(folder, os.path.join(desktop_sp2, folder), dirs_exist_ok=True)
            for fname in ("sp2_cockpitmaker_app.py", "build_release.py", "installer_app.py"):
                if os.path.isfile(fname):
                    shutil.copy2(fname, os.path.join(desktop_sp2, fname))
            shutil.copytree("dist", os.path.join(desktop_sp2, "dist"), dirs_exist_ok=True)
            print(f"  [SYNC] Actualizado también {desktop_sp2}")
        except Exception as ex:
            print(f"  [WARN] No se pudo sincronizar {desktop_sp2}: {ex}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Instalador y Desinstalador gráfico para SP2_CockpitMaker (Button Box & Telemetría SP2).

Empaqueta el build --onedir en payload.zip y realiza una instalación completa en Windows:
  - Extracción en %LOCALAPPDATA%\\Ecosistema_ButtonBox_SP2 (o carpeta elegida)
  - Accesos directos en Escritorio y Menú Inicio
  - Registro en Programas y Características (Desinstalar)
  - Instalación automática del plugin NethTelemetry + BepInEx 6 en SimplePlanes 2
  - Configuración automática de arduino-cli (core AVR y librerías)
"""

import argparse
import os
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
import zipfile

import customtkinter as ctk

from app import APP_AUTHOR, APP_NAME, APP_SHORT_NAME, APP_VERSION
from app.arduino_manager import check_arduino_environment, install_arduino_drivers, setup_arduino_environment
from app.sp2_installer import DEFAULT_SP2_DIR, find_simpleplanes2, install_sp2_plugin, is_valid_sp2_dir
from app.ui_theme import PALETTE, apply_window_icon, load_logo_ctk_image, make_card

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


def _bundle_dir() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def _create_shortcut(lnk_path: str, target_path: str, work_dir: str, desc: str) -> None:
    os.makedirs(os.path.dirname(lnk_path), exist_ok=True)
    ps = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{lnk_path.replace(chr(39), chr(39)*2)}'); "
        f"$s.TargetPath = '{target_path.replace(chr(39), chr(39)*2)}'; "
        f"$s.WorkingDirectory = '{work_dir.replace(chr(39), chr(39)*2)}'; "
        f"$s.Description = '{desc.replace(chr(39), chr(39)*2)}'; "
        "$s.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _register_uninstaller(install_dir: str, exe_path: str, uninst_cmd: str) -> None:
    try:
        import winreg

        key_path = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_SHORT_NAME}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
            winreg.SetValueEx(k, "Publisher", 0, winreg.REG_SZ, APP_AUTHOR)
            winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, install_dir)
            winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, exe_path)
            winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, uninst_cmd)
            winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
    except Exception:
        pass


def run_uninstall(install_dir: str) -> None:
    if not messagebox.askyesno("Desinstalar", f"¿Seguro que deseas desinstalar {APP_NAME}?\n\nCarpeta: {install_dir}"):
        return
    try:
        desktop_lnk = os.path.join(os.path.expanduser("~"), "Desktop", f"{APP_NAME}.lnk")
        start_dir = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", APP_NAME)
        if os.path.isfile(desktop_lnk):
            os.remove(desktop_lnk)
        if os.path.isdir(start_dir):
            shutil.rmtree(start_dir, ignore_errors=True)
        try:
            import winreg

            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_SHORT_NAME}")
        except OSError:
            pass
        if os.path.isdir(install_dir):
            shutil.rmtree(install_dir, ignore_errors=True)
            if os.path.isdir(install_dir):
                # Limpiar el propio Uninstaller.exe tras cerrarse
                subprocess.Popen(
                    ["cmd", "/c", "ping", "127.0.0.1", "-n", "2", ">nul", "&", "rmdir", "/s", "/q", install_dir],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
        messagebox.showinfo("Desinstalación completa", f"{APP_NAME} ha sido desinstalado.")
    except Exception as e:
        messagebox.showerror("Error", f"Error durante la desinstalación: {e}")


class InstallerWizard(ctk.CTk):
    """Asistente gráfico de instalación."""

    def __init__(self):
        super().__init__()
        self.title(f"Instalador — {APP_NAME} v{APP_VERSION}")
        self.geometry("780x690")
        self.minsize(720, 630)
        self.resizable(True, True)
        self.configure(fg_color=PALETTE["bg_root"])
        apply_window_icon(self)

        self.default_install_dir = os.path.join("C:\\", APP_SHORT_NAME)
        self.detected_sp2 = find_simpleplanes2(c_only=True) or ""
        self.sp2_display_path = self.detected_sp2 or DEFAULT_SP2_DIR
        self.installed_exe = ""

        self._build_ui()

    def _build_ui(self):
        hero = make_card(self)
        hero.pack(fill="x", padx=20, pady=(20, 12))
        hero_row = ctk.CTkFrame(hero, fg_color="transparent")
        hero_row.pack(fill="x", padx=18, pady=14)
        self._hero_logo = load_logo_ctk_image((48, 48))
        if self._hero_logo:
            ctk.CTkLabel(hero_row, image=self._hero_logo, text="").pack(side="left", padx=(0, 14))
        hero_txt = ctk.CTkFrame(hero_row, fg_color="transparent")
        hero_txt.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            hero_txt,
            text=f"INSTALADOR DE {APP_NAME.upper()}",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(anchor="w", pady=(0, 4))
        ctk.CTkLabel(
            hero_txt,
            text="Instala la suite unificada de Button Box + Telemetría SimplePlanes 2 lista para funcionar a la primera.",
            font=ctk.CTkFont(size=12),
            text_color=PALETTE["text_secondary"],
        ).pack(anchor="w")

        opts = make_card(self)
        opts.pack(fill="x", padx=20, pady=(0, 12))

        # Carpeta instalación
        r1 = ctk.CTkFrame(opts, fg_color="transparent")
        r1.pack(fill="x", padx=16, pady=(14, 8))
        ctk.CTkLabel(r1, text="Carpeta de instalación:", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        r1_in = ctk.CTkFrame(r1, fg_color="transparent")
        r1_in.pack(fill="x", pady=(4, 0))
        self.entry_dir = ctk.CTkEntry(r1_in)
        self.entry_dir.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.entry_dir.insert(0, self.default_install_dir)
        ctk.CTkButton(r1_in, text="Examinar…", width=100, fg_color=PALETTE["bg_card_alt"], command=self._browse_install).pack(side="left")

        # Opciones
        self.var_desktop = tk.BooleanVar(value=True)
        self.var_startmenu = tk.BooleanVar(value=True)
        self.var_sp2 = tk.BooleanVar(value=True)
        self.var_arduino = tk.BooleanVar(value=True)
        self.var_drivers = tk.BooleanVar(value=True)

        chk_frame = ctk.CTkFrame(opts, fg_color="transparent")
        chk_frame.pack(fill="x", padx=16, pady=6)
        ctk.CTkCheckBox(chk_frame, text="Crear acceso directo en el Escritorio", variable=self.var_desktop).pack(anchor="w", pady=3)
        ctk.CTkCheckBox(chk_frame, text="Crear acceso directo en el Menú Inicio", variable=self.var_startmenu).pack(anchor="w", pady=3)
        ctk.CTkCheckBox(chk_frame, text="Instalar plugin de telemetría (BepInEx 6 + NethTelemetry) en SimplePlanes 2", variable=self.var_sp2).pack(anchor="w", pady=3)

        sp2_row = ctk.CTkFrame(opts, fg_color="transparent")
        sp2_row.pack(fill="x", padx=36, pady=(0, 6))
        self.entry_sp2 = ctk.CTkEntry(sp2_row, placeholder_text=f"Ej. {DEFAULT_SP2_DIR}")
        self.entry_sp2.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.entry_sp2.insert(0, self.sp2_display_path)
        ctk.CTkButton(sp2_row, text="Buscar SP2…", width=100, fg_color=PALETTE["bg_card_alt"], command=self._browse_sp2).pack(side="left", padx=(0, 6))
        ctk.CTkButton(sp2_row, text="Auto-detectar", width=110, fg_color=PALETTE["bg_card_alt"], command=self._autodetect_sp2).pack(side="left")

        ctk.CTkCheckBox(
            opts,
            text="Configurar entorno Arduino (core arduino:avr y librerías si faltan)",
            variable=self.var_arduino,
        ).pack(anchor="w", padx=16, pady=(2, 4))
        ctk.CTkCheckBox(
            opts,
            text="Instalar drivers USB Arduino (Leonardo / Pro Micro / Nano)",
            variable=self.var_drivers,
        ).pack(anchor="w", padx=16, pady=(0, 14))

        # Botones inferiores (empaquetados antes del área expandible para que siempre estén visibles)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=20, pady=(0, 16))
        ctk.CTkLabel(foot, text=f"Creado por {APP_AUTHOR}", text_color=PALETTE["text_muted"], font=ctk.CTkFont(size=11, slant="italic")).pack(side="left")

        self.btn_launch = ctk.CTkButton(
            foot,
            text="🚀 Abrir Aplicación Ahora",
            fg_color=PALETTE["success"],
            hover_color=PALETTE["success_hover"],
            height=40,
            font=ctk.CTkFont(weight="bold"),
            command=self._launch_app,
        )
        self.btn_install = ctk.CTkButton(
            foot,
            text="📦 Instalar Ahora",
            fg_color=PALETTE["accent"],
            hover_color=PALETTE["accent_hover"],
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._start_install,
        )
        self.btn_install.pack(side="right")

        # Progreso y log
        prog_card = make_card(self)
        prog_card.pack(fill="both", expand=True, padx=20, pady=(0, 12))
        self.progress = ctk.CTkProgressBar(prog_card)
        self.progress.pack(fill="x", padx=16, pady=(12, 8))
        self.progress.set(0.0)

        self.txt_log = ctk.CTkTextbox(prog_card, height=120, font=ctk.CTkFont(family="Consolas", size=11))
        self.txt_log.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self.txt_log.insert("0.0", "Listo para instalar. Pulsa 'Instalar Ahora'.\n")
        self.txt_log.configure(state="disabled")

    def _browse_install(self):
        d = filedialog.askdirectory(title="Elige carpeta de instalación")
        if d:
            self.entry_dir.delete(0, "end")
            self.entry_dir.insert(0, os.path.join(d, APP_SHORT_NAME))

    def _browse_sp2(self):
        d = filedialog.askdirectory(title="Selecciona carpeta de SimplePlanes 2")
        if d:
            self.entry_sp2.delete(0, "end")
            self.entry_sp2.insert(0, d)
            if is_valid_sp2_dir(d):
                self.var_sp2.set(True)

    def _autodetect_sp2(self):
        found = find_simpleplanes2()
        if found:
            self.entry_sp2.delete(0, "end")
            self.entry_sp2.insert(0, found)
            self.var_sp2.set(True)
        else:
            messagebox.showinfo("SimplePlanes 2", "No se detectó SimplePlanes 2 automáticamente. Usa 'Buscar SP2…' para elegir su carpeta.")

    def _log(self, msg: str):
        try:
            self.after(0, self._append_log, msg)
        except RuntimeError:
            pass

    def _append_log(self, msg: str):
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", msg + "\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _set_progress(self, val: float):
        try:
            self.after(0, self.progress.set, val)
        except RuntimeError:
            pass

    def _start_install(self):
        install_dir = self.entry_dir.get().strip()
        if not install_dir:
            messagebox.showerror("Error", "Indica una carpeta de instalación válida.")
            return
        self.btn_install.configure(state="disabled", text="Instalando…")
        threading.Thread(target=self._run_install, args=(install_dir,), daemon=True).start()

    def _run_install(self, install_dir: str):
        payload_zip = os.path.join(_bundle_dir(), "payload.zip")
        if not os.path.isfile(payload_zip):
            self._log(f"❌ No se encontró payload.zip en {_bundle_dir()}")
            self.after(0, lambda: self.btn_install.configure(state="normal", text="📦 Instalar Ahora"))
            return

        try:
            self._set_progress(0.1)
            self._log(f"Creando carpeta de destino: {install_dir}")
            os.makedirs(install_dir, exist_ok=True)

            self._log("Extrayendo aplicación y recursos…")
            with zipfile.ZipFile(payload_zip, "r") as zf:
                members = zf.infolist()
                total = max(1, len(members))
                for idx, m in enumerate(members):
                    zf.extract(m, install_dir)
                    if idx % 20 == 0:
                        self._set_progress(0.1 + 0.45 * (idx / total))

            exe_path = os.path.join(install_dir, f"{APP_SHORT_NAME}.exe")
            self.installed_exe = exe_path
            internal_dir = os.path.join(install_dir, "_internal")
            os.environ["SP2_COCKPITMAKER_RESOURCE_DIR"] = internal_dir if os.path.isdir(internal_dir) else install_dir
            os.environ["SP2_COCKPITMAKER_DATA_DIR"] = install_dir
            self._set_progress(0.6)
            self._log("✅ Archivos extraídos correctamente.")

            if self.var_desktop.get():
                lnk = os.path.join(os.path.expanduser("~"), "Desktop", f"{APP_NAME}.lnk")
                _create_shortcut(lnk, exe_path, install_dir, APP_NAME)
                self._log("✅ Acceso directo creado en Escritorio.")

            if self.var_startmenu.get():
                start_dir = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", APP_NAME)
                _create_shortcut(os.path.join(start_dir, f"{APP_NAME}.lnk"), exe_path, install_dir, APP_NAME)
                self._log("✅ Acceso directo creado en Menú Inicio.")

            # Crear script desinstalador
            uninst_bat = os.path.join(install_dir, "Desinstalar.bat")
            uninst_exe_copy = os.path.join(install_dir, "Uninstaller.exe")
            if getattr(sys, "frozen", False):
                shutil.copy2(sys.executable, uninst_exe_copy)
                uninst_cmd = f'"{uninst_exe_copy}" --uninstall "{install_dir}"'
            else:
                uninst_cmd = f'"{uninst_bat}"'
            with open(uninst_bat, "w", encoding="utf-8") as fb:
                fb.write(f"@echo off\n{uninst_cmd}\n")
            _register_uninstaller(install_dir, exe_path, uninst_cmd)
            self._set_progress(0.72)

            if self.var_sp2.get():
                sp2_dir = self.entry_sp2.get().strip()
                if not is_valid_sp2_dir(sp2_dir):
                    sp2_dir = find_simpleplanes2() or sp2_dir
                if is_valid_sp2_dir(sp2_dir):
                    self._log(f"Instalando plugin en SimplePlanes 2 ({sp2_dir})…")
                    ok_sp2, msg_sp2 = install_sp2_plugin(sp2_dir)
                    self._log(("✅ " if ok_sp2 else "⚠️ ") + msg_sp2)
                else:
                    self._log("⚠️ SimplePlanes 2 no detectado en esa ruta; podrás instalar el plugin luego desde 'Inicio & Setup SP2'.")
            self._set_progress(0.85)

            if self.var_arduino.get():
                st = check_arduino_environment()
                if st["ready"]:
                    self._log("✅ Entorno Arduino ya está configurado.")
                else:
                    self._log("Configurando entorno Arduino (arduino:avr + librerías)…")
                    setup_arduino_environment(self._log)

            if self.var_drivers.get():
                install_arduino_drivers(self._log)

            self._set_progress(1.0)
            self._log("🎉 ¡Instalación completada con éxito!")
            self.after(0, self._on_install_done)
        except Exception as e:
            self._log(f"❌ Error durante la instalación: {e}")
            self.after(0, lambda: self.btn_install.configure(state="normal", text="📦 Reintentar Instalación"))

    def _on_install_done(self):
        self.btn_install.pack_forget()
        self.btn_launch.pack(side="right")

    def _launch_app(self):
        if self.installed_exe and os.path.isfile(self.installed_exe):
            subprocess.Popen([self.installed_exe], cwd=os.path.dirname(self.installed_exe))
        self.destroy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--uninstall", default=None)
    args = parser.parse_args()

    if args.uninstall:
        root = ctk.CTk()
        root.withdraw()
        run_uninstall(args.uninstall)
        return

    wiz = InstallerWizard()
    wiz.mainloop()


if __name__ == "__main__":
    main()

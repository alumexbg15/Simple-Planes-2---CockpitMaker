"""Vista de Inicio, Asistente de Instalación SP2 y Diagnóstico en Tiempo Real."""

import threading
import tkinter.filedialog as filedialog
from tkinter import messagebox
import customtkinter as ctk

from app.arduino_manager import (
    check_arduino_environment,
    list_serial_ports_detailed,
    setup_arduino_environment,
)
from app.sp2_installer import (
    DEFAULT_SP2_DIR,
    find_simpleplanes2,
    get_plugin_status,
    install_sp2_plugin,
    uninstall_sp2_plugin,
)
from app.ui_theme import PALETTE, make_card, status_color


class HomeView(ctk.CTkScrollableFrame):
    """Panel principal con asistente de configuración automática y diagnóstico."""

    def __init__(self, parent, app_ctrl):
        super().__init__(parent, fg_color="transparent")
        self.app_ctrl = app_ctrl
        self.sp2_path = find_simpleplanes2(c_only=True) or DEFAULT_SP2_DIR

        self._build_ui()
        self.refresh_diagnostics()

    def _build_ui(self):
        # Encabezado de bienvenida
        hero = make_card(self)
        hero.pack(fill="x", padx=6, pady=(0, 12))
        ctk.CTkLabel(
            hero,
            text="ASISTENTE DE INICIO RÁPIDO Y DIAGNÓSTICO",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=PALETTE["text_primary"],
        ).pack(anchor="w", padx=18, pady=(14, 4))
        ctk.CTkLabel(
            hero,
            text="Todo lo que necesitas para que tu Button Box y la Telemetría de SimplePlanes 2 funcionen a la primera desde un solo lugar.",
            font=ctk.CTkFont(size=12),
            text_color=PALETTE["text_secondary"],
        ).pack(anchor="w", padx=18, pady=(0, 14))

        # --- Fila de tarjetas de estado rápido ---
        cards_row = ctk.CTkFrame(self, fg_color="transparent")
        cards_row.pack(fill="x", padx=6, pady=(0, 12))
        cards_row.columnconfigure((0, 1, 2), weight=1)

        self.card_udp = self._make_stat_card(cards_row, 0, "📡 Telemetría SP2 (UDP 5555)", "Esperando juego…", PALETTE["warning"])
        self.card_arduinos = self._make_stat_card(cards_row, 1, "🔌 Arduinos Telemetría", "0 conectados", PALETTE["text_secondary"])
        self.card_bbox = self._make_stat_card(cards_row, 2, "🎛️ Button Box (Calibración)", "Desconectado", PALETTE["warning"])

        # --- Paso 1: Plugin SimplePlanes 2 ---
        sp2_card = make_card(self)
        sp2_card.pack(fill="x", padx=6, pady=(0, 12))

        sp2_hdr = ctk.CTkFrame(sp2_card, fg_color="transparent")
        sp2_hdr.pack(fill="x", padx=16, pady=(12, 6))
        ctk.CTkLabel(
            sp2_hdr,
            text="1. Plugin de Telemetría para SimplePlanes 2 (BepInEx 6 + NethTelemetry)",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(side="left")
        self.lbl_sp2_badge = ctk.CTkLabel(
            sp2_hdr,
            text="Comprobando…",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=PALETTE["warning"],
        )
        self.lbl_sp2_badge.pack(side="right")

        path_row = ctk.CTkFrame(sp2_card, fg_color="transparent")
        path_row.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkLabel(path_row, text="Carpeta del juego:", width=130, anchor="w").pack(side="left")
        self.entry_sp2_path = ctk.CTkEntry(path_row, placeholder_text=f"Ej. {DEFAULT_SP2_DIR}")
        self.entry_sp2_path.pack(side="left", fill="x", expand=True, padx=(4, 8))
        if self.sp2_path:
            self.entry_sp2_path.insert(0, self.sp2_path)
        ctk.CTkButton(path_row, text="Buscar…", width=90, command=self._browse_sp2).pack(side="left", padx=(0, 6))
        ctk.CTkButton(path_row, text="Auto-detectar", width=110, fg_color=PALETTE["bg_card_alt"], command=self._autodetect_sp2).pack(side="left")

        btn_sp2_row = ctk.CTkFrame(sp2_card, fg_color="transparent")
        btn_sp2_row.pack(fill="x", padx=16, pady=(2, 14))
        self.btn_install_sp2 = ctk.CTkButton(
            btn_sp2_row,
            text="🚀 Instalar / Actualizar Plugin en SimplePlanes 2",
            fg_color=PALETTE["success"],
            hover_color=PALETTE["success_hover"],
            font=ctk.CTkFont(weight="bold"),
            height=36,
            command=self._install_sp2,
        )
        self.btn_install_sp2.pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            btn_sp2_row,
            text="Desinstalar Plugin",
            fg_color=PALETTE["bg_card_alt"],
            hover_color=PALETTE["danger"],
            height=36,
            command=self._uninstall_sp2,
        ).pack(side="left")

        # --- Paso 2: Entorno de Compilación Arduino ---
        ard_card = make_card(self)
        ard_card.pack(fill="x", padx=6, pady=(0, 12))

        ard_hdr = ctk.CTkFrame(ard_card, fg_color="transparent")
        ard_hdr.pack(fill="x", padx=16, pady=(12, 6))
        ctk.CTkLabel(
            ard_hdr,
            text="2. Entorno de Grabación Arduino (arduino-cli + Placas AVR + Librerías)",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(side="left")
        self.lbl_ard_badge = ctk.CTkLabel(
            ard_hdr,
            text="Verificando…",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=PALETTE["warning"],
        )
        self.lbl_ard_badge.pack(side="right")

        self.lbl_ard_detail = ctk.CTkLabel(
            ard_card,
            text="Comprobando soporte de placas Arduino y librerías (Joystick, NeoPixel, Servo, TFT)...",
            font=ctk.CTkFont(size=12),
            text_color=PALETTE["text_secondary"],
            justify="left",
        )
        self.lbl_ard_detail.pack(anchor="w", padx=16, pady=(0, 8))

        ard_btns = ctk.CTkFrame(ard_card, fg_color="transparent")
        ard_btns.pack(fill="x", padx=16, pady=(0, 12))
        self.btn_setup_ard = ctk.CTkButton(
            ard_btns,
            text="⚙️ Instalar / Reparar Entorno Arduino Automáticamente",
            fg_color=PALETTE["accent"],
            hover_color=PALETTE["accent_hover"],
            font=ctk.CTkFont(weight="bold"),
            height=36,
            command=self._run_arduino_setup,
        )
        self.btn_setup_ard.pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            ard_btns,
            text="↻ Re-verificar",
            width=120,
            fg_color=PALETTE["bg_card_alt"],
            height=36,
            command=self.refresh_diagnostics,
        ).pack(side="left")

        self.txt_setup_log = ctk.CTkTextbox(ard_card, height=90, font=ctk.CTkFont(family="Consolas", size=11))
        self.txt_setup_log.pack(fill="x", padx=16, pady=(0, 14))
        self.txt_setup_log.insert("0.0", "Listo. Si falta algún componente Arduino, pulsa 'Instalar / Reparar Entorno Arduino'.\n")
        self.txt_setup_log.configure(state="disabled")

        # --- Paso 3: Puertos COM / Placas USB Detectadas ---
        usb_card = make_card(self)
        usb_card.pack(fill="x", padx=6, pady=(0, 12))
        usb_hdr = ctk.CTkFrame(usb_card, fg_color="transparent")
        usb_hdr.pack(fill="x", padx=16, pady=(12, 6))
        ctk.CTkLabel(
            usb_hdr,
            text="3. Placas y Puertos COM USB Detectados en este PC",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(side="left")
        ctk.CTkButton(
            usb_hdr,
            text="↻ Actualizar Puertos",
            width=140,
            fg_color=PALETTE["bg_card_alt"],
            command=self.refresh_ports_list,
        ).pack(side="right")

        self.usb_list_frame = ctk.CTkFrame(usb_card, fg_color="transparent")
        self.usb_list_frame.pack(fill="x", padx=16, pady=(0, 14))

        # --- Accesos rápidos ---
        nav_card = make_card(self)
        nav_card.pack(fill="x", padx=6, pady=(0, 8))
        ctk.CTkLabel(nav_card, text="Accesos Directos", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=16, pady=(12, 8))
        nav_row = ctk.CTkFrame(nav_card, fg_color="transparent")
        nav_row.pack(fill="x", padx=16, pady=(0, 14))
        for text, view_key in [
            ("📡 Configurar Telemetría SP2", "telemetry"),
            ("💡 Panel de Luces", "lights"),
            ("💻 Grabar Firmware Arduino", "firmware"),
            ("🛠️ Diseñar Button Box", "circuit"),
            ("🎛️ Calibrar Button Box", "calibration"),
        ]:
            ctk.CTkButton(
                nav_row,
                text=text,
                height=36,
                fg_color=PALETTE["bg_card_alt"],
                hover_color=PALETTE["accent"],
                command=lambda k=view_key: self.app_ctrl.select_view(k),
            ).pack(side="left", padx=(0, 10))

    def _make_stat_card(self, parent, col: int, title: str, initial_val: str, color: str):
        card = make_card(parent)
        card.grid(row=0, column=col, sticky="ew", padx=5)
        ctk.CTkLabel(card, text=title, font=ctk.CTkFont(size=12, weight="bold"), text_color=PALETTE["text_secondary"]).pack(anchor="w", padx=14, pady=(12, 4))
        lbl = ctk.CTkLabel(card, text=initial_val, font=ctk.CTkFont(size=14, weight="bold"), text_color=color)
        lbl.pack(anchor="w", padx=14, pady=(0, 12))
        return lbl

    def _log(self, msg: str):
        try:
            self.after(0, self._append_log, msg)
        except RuntimeError:
            pass

    def _append_log(self, msg: str):
        self.txt_setup_log.configure(state="normal")
        self.txt_setup_log.insert("end", msg + "\n")
        self.txt_setup_log.see("end")
        self.txt_setup_log.configure(state="disabled")

    def _browse_sp2(self):
        folder = filedialog.askdirectory(title="Selecciona la carpeta de SimplePlanes 2")
        if folder:
            self.entry_sp2_path.delete(0, "end")
            self.entry_sp2_path.insert(0, folder)
            self._update_sp2_status()

    def _autodetect_sp2(self):
        found = find_simpleplanes2()
        if found:
            self.entry_sp2_path.delete(0, "end")
            self.entry_sp2_path.insert(0, found)
        else:
            messagebox.showinfo("SimplePlanes 2", "No se detectó automáticamente. Usa 'Buscar…' para elegir la carpeta del juego.")
        self._update_sp2_status()

    def _update_sp2_status(self):
        st = get_plugin_status(self.entry_sp2_path.get().strip())
        if st["installed"]:
            self.lbl_sp2_badge.configure(text="✅ Plugin Instalado", text_color=PALETTE["success"])
        elif st["game_found"]:
            self.lbl_sp2_badge.configure(text="⚠️ Falta Instalar Plugin", text_color=PALETTE["warning"])
        else:
            self.lbl_sp2_badge.configure(text="❌ Juego no encontrado", text_color=PALETTE["danger"])

    def _install_sp2(self):
        path = self.entry_sp2_path.get().strip()
        ok, msg = install_sp2_plugin(path)
        self._update_sp2_status()
        if ok:
            messagebox.showinfo("Plugin SimplePlanes 2", msg)
        else:
            messagebox.showerror("Plugin SimplePlanes 2", msg)

    def _uninstall_sp2(self):
        path = self.entry_sp2_path.get().strip()
        ok, msg = uninstall_sp2_plugin(path)
        self._update_sp2_status()
        if ok:
            messagebox.showinfo("Plugin SimplePlanes 2", msg)
        else:
            messagebox.showerror("Plugin SimplePlanes 2", msg)

    def refresh_diagnostics(self):
        self._update_sp2_status()
        self.refresh_ports_list()
        threading.Thread(target=self._check_arduino_bg, daemon=True).start()

    def _check_arduino_bg(self):
        st = check_arduino_environment()
        try:
            self.after(0, self._apply_arduino_status, st)
        except RuntimeError:
            pass

    def _apply_arduino_status(self, st: dict):
        if st["ready"]:
            esp_txt = " + ESP32/S3" if st.get("esp32_ok") else " (ESP32 opcional no detectado)"
            self.lbl_ard_badge.configure(text="✅ Todo Listo", text_color=PALETTE["success"])
            self.lbl_ard_detail.configure(
                text=f"arduino-cli, soporte AVR{esp_txt} y todas las librerías están listas."
            )
        elif not st["cli_ok"]:
            self.lbl_ard_badge.configure(text="❌ Falta arduino-cli", text_color=PALETTE["danger"])
            self.lbl_ard_detail.configure(text="No se encontró bin/arduino-cli.exe.")
        else:
            faltan = []
            if not st["avr_ok"]:
                faltan.append("Core arduino:avr")
            if st["libs_missing"]:
                faltan.append("Librerías: " + ", ".join(st["libs_missing"]))
            self.lbl_ard_badge.configure(text="⚠️ Requiere Configuración", text_color=PALETTE["warning"])
            self.lbl_ard_detail.configure(text="Falta: " + " | ".join(faltan) + ". Pulsa el botón inferior para instalarlo en 1 clic.")

    def _run_arduino_setup(self):
        self.btn_setup_ard.configure(state="disabled", text="Instalando componentes Arduino…")

        def worker():
            ok = setup_arduino_environment(self._log)
            st = check_arduino_environment()
            try:
                self.after(0, self._finish_arduino_setup, ok, st)
            except RuntimeError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _finish_arduino_setup(self, ok: bool, st: dict):
        self.btn_setup_ard.configure(state="normal", text="⚙️ Instalar / Reparar Entorno Arduino Automáticamente")
        self._apply_arduino_status(st)
        if ok and st["ready"]:
            self._append_log("🎉 Entorno Arduino 100% operativo.")

    def refresh_ports_list(self):
        for w in self.usb_list_frame.winfo_children():
            w.destroy()
        ports = list_serial_ports_detailed()
        if not ports:
            ctk.CTkLabel(
                self.usb_list_frame,
                text="No se detectan dispositivos Arduino/USB en puertos COM en este momento.",
                text_color=PALETTE["text_secondary"],
            ).pack(anchor="w", pady=4)
            return
        for p in ports:
            row = ctk.CTkFrame(self.usb_list_frame, fg_color=PALETTE["bg_card_alt"], corner_radius=6)
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=f"🔌 {p['device']}", font=ctk.CTkFont(weight="bold", family="Consolas"), width=90, anchor="w").pack(side="left", padx=12, pady=6)
            ctk.CTkLabel(row, text=p["description"], anchor="w").pack(side="left", fill="x", expand=True, padx=6)

    def update_live_summary(self, udp_text: str, udp_col: str, workers: list, bbox_connected: bool, bbox_port: str):
        self.card_udp.configure(text=udp_text, text_color=status_color(udp_col))
        connected_count = 0
        for w in workers:
            with w.lock:
                if w.conn is not None:
                    connected_count += 1
        total = len(workers)
        ard_col = "green" if connected_count > 0 else ("orange" if total > 0 else "gray")
        self.card_arduinos.configure(text=f"{connected_count} / {total} conectados", text_color=status_color(ard_col))
        if bbox_connected:
            self.card_bbox.configure(text=f"Conectado ({bbox_port})", text_color=PALETTE["success"])
        else:
            self.card_bbox.configure(text="Desconectado", text_color=PALETTE["warning"])

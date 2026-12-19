"""Vista principal de configuración Multi Controlador y puente de telemetría SimplePlanes 2."""

import json
import os
import threading
import time
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
import customtkinter as ctk

from app.arduino_manager import (
    BOARD_TARGETS,
    CURRENT_CIRCUIT_LABEL,
    MANUAL_PINS_ONLY_LABEL,
    NO_INPUT_PROFILE_LABEL,
    build_combined_io_plan,
    check_arduino_environment,
    compile_and_upload,
    detect_board_name_from_port,
    extract_com_port,
    get_board_preset_description,
    list_circuit_profiles,
    list_serial_ports_detailed,
    load_circuit_profile_elements,
    prepare_universal_board_sketch,
    setup_arduino_environment,
)
from app.telemetry_engine import (
    BUTTON_MODES,
    BUTTON_MODE_CODE_TO_LABEL,
    COCKPIT_VARIABLES,
    HID_ONLY_ACTION,
    HW_TYPES,
    KEY_CHOICES,
    SYNC_TELEMETRY_VARS,
    VAR_NAMES,
    VARIABLE_CODE_TO_LABEL,
    get_config_path,
    get_profiles_dir,
    normalize_button_entry,
    parse_float,
    save_config,
)
from app.ui_theme import PALETTE, make_card, status_color


class TelemetryConfigView(ctk.CTkScrollableFrame):
    """Configurador Multi Controlador, mapeo de canales, Variables físicas, perfiles y subida de preset."""

    TAB_CFG = "⚙️ Configuración Multi Controlador"
    TAB_UPLOAD = "⬆️ Configurar / Subir Placa"

    def __init__(self, parent, telemetry_mgr, app_ctrl=None):
        super().__init__(parent, fg_color="transparent")
        self.tm = telemetry_mgr
        self.app_ctrl = app_ctrl
        self.selected_board_idx = 0
        self._body_stacked = False
        self.tm.on_external_config_change = self._on_external_tm_change

        # Pestañas superiores bien visibles: Configuración | Subir Placa
        self.tab_switch = ctk.CTkSegmentedButton(
            self,
            values=[self.TAB_CFG, self.TAB_UPLOAD],
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            selected_color=PALETTE["accent"],
            selected_hover_color=PALETTE["accent_hover"],
            command=self._on_tab_changed,
        )
        self.tab_switch.pack(fill="x", padx=6, pady=(0, 10))
        self._cfg = ctk.CTkFrame(self, fg_color="transparent")
        self._cfg.pack(fill="x")
        self._upload = ctk.CTkFrame(self, fg_color="transparent")
        self.tab_switch.set(self.TAB_CFG)

        self._build_ui()
        self._build_upload_tab()
        self._refresh_board_list()
        self._load_board_into_ui(0)
        self._refresh_button_map_list()

    def _on_external_tm_change(self):
        try:
            self.after(0, self._reload_from_tm)
        except RuntimeError:
            pass

    def _reload_from_tm(self):
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        self._refresh_board_list()
        if hasattr(self, "tree"):
            self._load_board_into_ui(self.selected_board_idx)
        if hasattr(self, "bmap_list"):
            self._refresh_button_map_list()

    def open_upload_tab(self):
        self.tab_switch.set(self.TAB_UPLOAD)
        self._on_tab_changed(self.TAB_UPLOAD)

    def _on_tab_changed(self, value: str):
        if value == self.TAB_UPLOAD:
            self._cfg.pack_forget()
            self._upload.pack(fill="x")
            self._refresh_upload_profiles()
            self._update_upload_target()
        else:
            self._upload.pack_forget()
            self._cfg.pack(fill="x")

    # ------------------------------------------------------------------
    # Pestaña "Configurar / Subir Placa" (Preset automático según placa)
    # ------------------------------------------------------------------
    def _build_upload_tab(self):
        card = make_card(self._upload)
        card.pack(fill="x", padx=6, pady=(0, 10))

        ctk.CTkLabel(
            card,
            text="⬆️ PRESET AUTOMÁTICO SEGÚN LA PLACA",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=14, pady=(12, 2))
        ctk.CTkLabel(
            card,
            text=(
                "Solo elige tu Modelo de Placa y súbelo una vez. Después podrás cambiar todo en vivo desde 'Multi Controlador' "
                "(Mapa, Giroscopio/Horizonte, Radar, Reloj, Pista, Servos, LEDs WS2812, PWM, TM1637) sin volver a flashear."
            ),
            font=ctk.CTkFont(size=11),
            text_color=PALETTE["text_secondary"],
            wraplength=860,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 10))

        form = ctk.CTkFrame(card, fg_color=PALETTE["bg_card_alt"], corner_radius=8)
        form.pack(fill="x", padx=14, pady=(0, 10))
        form.columnconfigure(1, weight=1)

        ctk.CTkLabel(form, text="Placa (Multi Controlador):", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, padx=12, pady=(10, 4), sticky="w"
        )
        self.up_board_sel_var = tk.StringVar()
        self.up_board_sel_combo = ctk.CTkComboBox(
            form,
            variable=self.up_board_sel_var,
            values=["—"],
            state="readonly",
            command=self._on_upload_target_selected,
        )
        self.up_board_sel_combo.grid(row=0, column=1, columnspan=2, padx=(4, 12), pady=(10, 4), sticky="ew")

        ctk.CTkLabel(form, text="Puerto COM:", font=ctk.CTkFont(weight="bold")).grid(row=1, column=0, padx=12, pady=4, sticky="w")
        self.up_port_var = tk.StringVar()
        self.up_port_combo = ctk.CTkComboBox(
            form,
            variable=self.up_port_var,
            values=self._port_values(),
            command=self._on_upload_port_changed,
        )
        self.up_port_combo.grid(row=1, column=1, padx=(4, 6), pady=4, sticky="ew")
        ctk.CTkButton(form, text="↻ Puertos", width=110, fg_color=PALETTE["bg_card"], command=self._refresh_upload_ports).grid(
            row=1, column=2, padx=(0, 12), pady=4
        )

        ctk.CTkLabel(form, text="Modelo de Placa:", font=ctk.CTkFont(weight="bold")).grid(row=2, column=0, padx=12, pady=4, sticky="w")
        board_names = list(BOARD_TARGETS.keys())
        self.up_board_var = tk.StringVar(value=board_names[0])
        ctk.CTkComboBox(
            form,
            variable=self.up_board_var,
            values=board_names,
            state="readonly",
            command=lambda _v: self._update_upload_preview(),
        ).grid(row=2, column=1, columnspan=2, padx=(4, 12), pady=4, sticky="ew")

        self.up_profile_lbl = ctk.CTkLabel(form, text="Botones Entrada (opcional):", font=ctk.CTkFont(weight="bold"))
        self.up_profile_lbl.grid(row=3, column=0, padx=12, pady=4, sticky="w")
        self.up_profile_var = tk.StringVar(value=NO_INPUT_PROFILE_LABEL)
        self.up_profile_combo = ctk.CTkComboBox(
            form,
            variable=self.up_profile_var,
            values=[NO_INPUT_PROFILE_LABEL],
            state="readonly",
            command=lambda _v: self._update_upload_preview(),
        )
        self.up_profile_combo.grid(row=3, column=1, padx=(4, 6), pady=4, sticky="ew")
        self.up_profile_btn = ctk.CTkButton(
            form, text="↻ Perfiles", width=110, fg_color=PALETTE["bg_card"], command=self._refresh_upload_profiles
        )
        self.up_profile_btn.grid(row=3, column=2, padx=(0, 12), pady=4)

        self.up_extra_lbl = ctk.CTkLabel(form, text="Pines botones manuales:", font=ctk.CTkFont(weight="bold"))
        self.up_extra_lbl.grid(row=4, column=0, padx=12, pady=4, sticky="w")
        self.up_extra_pins_var = tk.StringVar(value="")
        self.up_extra_entry = ctk.CTkEntry(
            form,
            textvariable=self.up_extra_pins_var,
            placeholder_text="Opcional: ej. 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13",
        )
        self.up_extra_entry.grid(row=4, column=1, padx=(4, 6), pady=4, sticky="ew")
        self.up_extra_entry.bind("<KeyRelease>", lambda _e: self._update_upload_preview())
        self.up_extra_btn = ctk.CTkButton(
            form,
            text="11 Pines Leo",
            width=110,
            fg_color=PALETTE["bg_card"],
            command=self._fill_11btn_leonardo_pins,
        )
        self.up_extra_btn.grid(row=4, column=2, padx=(0, 12), pady=4)

        self.up_desc_lbl = ctk.CTkLabel(
            form, text="", font=ctk.CTkFont(size=11), text_color=PALETTE["accent"], anchor="w", justify="left", wraplength=780
        )
        self.up_desc_lbl.grid(row=5, column=0, columnspan=3, padx=12, pady=(4, 10), sticky="w")

        ctk.CTkLabel(
            card,
            text="Resumen del Preset Universal para esta Placa:",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(anchor="w", padx=14, pady=(0, 4))
        self.up_preview = ctk.CTkTextbox(card, height=135, font=ctk.CTkFont(family="Consolas", size=12))
        self.up_preview.pack(fill="x", padx=14, pady=(0, 10))
        self.up_preview.configure(state="disabled")

        act_row = ctk.CTkFrame(card, fg_color="transparent")
        act_row.pack(fill="x", padx=14, pady=(0, 10))
        self.up_btn = ctk.CTkButton(
            act_row,
            text="🚀 Configurar / Subir Preset a la Placa",
            fg_color=PALETTE["accent"],
            hover_color=PALETTE["accent_hover"],
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._start_upload,
        )
        self.up_btn.pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            act_row,
            text="← Volver a Multi Controlador",
            fg_color=PALETTE["bg_card_alt"],
            height=40,
            command=lambda: (self.tab_switch.set(self.TAB_CFG), self._on_tab_changed(self.TAB_CFG)),
        ).pack(side="left")

        self.up_console = ctk.CTkTextbox(card, height=180, font=ctk.CTkFont(family="Consolas", size=12))
        self.up_console.pack(fill="x", padx=14, pady=(0, 14))
        self.up_console.insert(
            "0.0",
            "Consola lista. Selecciona tu Modelo de Placa y pulsa 'Configurar / Subir Preset a la Placa'.\n",
        )
        self.up_console.configure(state="disabled")

        self._refresh_upload_profiles()
        self._update_upload_preview()

    def _fill_11btn_leonardo_pins(self):
        self.up_profile_var.set(MANUAL_PINS_ONLY_LABEL)
        self.up_extra_pins_var.set("2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13")
        self._update_upload_preview()

    def _on_upload_port_changed(self, choice: str):
        det = detect_board_name_from_port(choice)
        if det:
            self.up_board_var.set(det)
        self._update_upload_preview()

    def _refresh_upload_ports(self):
        self.up_port_combo.configure(values=self._port_values())

    def _refresh_upload_profiles(self):
        values = (
            [NO_INPUT_PROFILE_LABEL, CURRENT_CIRCUIT_LABEL]
            + list_circuit_profiles()
            + [MANUAL_PINS_ONLY_LABEL]
        )
        self.up_profile_combo.configure(values=values)
        if self.up_profile_var.get() not in values:
            self.up_profile_var.set(NO_INPUT_PROFILE_LABEL)
        self._update_upload_preview()

    def _on_upload_target_selected(self, choice: str):
        if choice.startswith("[") and "]" in choice:
            try:
                idx = int(choice.split("]")[0][1:]) - 1
                self._load_board_into_ui(idx)
                return
            except ValueError:
                pass
        self._update_upload_preview()

    def _selected_board_channels(self) -> list[dict]:
        boards = self.tm.config.get("arduinos", [])
        if not boards:
            return []
        b = boards[min(self.selected_board_idx, len(boards) - 1)]
        return list(b.get("channels", []))

    def _update_upload_target(self):
        boards = self.tm.config.get("arduinos", [])
        if not boards:
            self.up_board_sel_combo.configure(values=["(sin placas: añade una en Configuración)"])
            self.up_board_sel_var.set("(sin placas: añade una en Configuración)")
            self._update_upload_preview()
            return
        labels = [f"[{i + 1}] {b.get('name', 'Arduino')} ({b.get('port', '')})" for i, b in enumerate(boards)]
        self.up_board_sel_combo.configure(values=labels)
        idx = min(self.selected_board_idx, len(boards) - 1)
        self.up_board_sel_var.set(labels[idx])
        b = boards[idx]
        port = extract_com_port(self.b_port_var.get()) or b.get("port", "")
        if port:
            self.up_port_var.set(port)

        # 1. Auto-detectar modelo real por el USB del puerto COM (ej. 0x303A = ESP32-S3 SuperMini)
        det = detect_board_name_from_port(port)
        if det:
            self.up_board_var.set(det)
        else:
            bname_u = b.get("name", "").upper()
            has_tft = any(
                ("Mapa Navegación TFT" in str(c.get("type", "")) or str(c.get("type", "")).startswith("Pantalla TFT —"))
                for c in b.get("channels", [])
            )
            if "S3" in bname_u:
                self.up_board_var.set("ESP32-S3 SuperMini (USB HID + TFT)")
            elif "ESP32" in bname_u or has_tft:
                self.up_board_var.set("ESP32-WROOM-32D (Dev Module)")
            elif "PRO MICRO" in bname_u:
                self.up_board_var.set("Arduino Pro Micro (5V 16MHz / Leonardo)")
            elif "LEONARDO" in bname_u:
                self.up_board_var.set("Arduino Leonardo R3 (ATmega32U4)")
        self._update_upload_preview()

    def _upload_circuit_elements(self) -> list:
        profile = self.up_profile_var.get()
        if profile in (NO_INPUT_PROFILE_LABEL, MANUAL_PINS_ONLY_LABEL):
            return []
        if profile != CURRENT_CIRCUIT_LABEL:
            return load_circuit_profile_elements(profile)
        if self.app_ctrl is not None:
            return self.app_ctrl.get_circuit_elements()
        return []

    def _set_textbox(self, box, text: str):
        box.configure(state="normal")
        box.delete("0.0", "end")
        box.insert("0.0", text)
        box.configure(state="disabled")

    def _update_upload_preview(self):
        if not hasattr(self, "up_preview"):
            return
        board_label = self.up_board_var.get()
        fqbn = BOARD_TARGETS.get(board_label, "arduino:avr:leonardo")
        self.up_desc_lbl.configure(text="✓ " + get_board_preset_description(board_label))

        try:
            elems = self._upload_circuit_elements()
        except Exception as ex:
            self._set_textbox(self.up_preview, f"No se pudo leer el perfil: {ex}")
            return

        extra_pins = self.up_extra_pins_var.get() if self.up_profile_var.get() != NO_INPUT_PROFILE_LABEL else ""
        chans = self._selected_board_channels()
        plan = build_combined_io_plan(elems, extra_pins, chans, fqbn)

        out_lines = []
        if fqbn.startswith("esp32:"):
            tft_p = "SCK=12, MOSI=11, CS=10, DC=9, RST=8, BLK=7" if "esp32s3" in fqbn else "SCK=18, MOSI=23, CS=5, DC=16, RST=17, BLK=4"
            out_lines.append(f"=== PANTALLA TFT GC9A01 ({tft_p}) ===")
            out_lines.append("  Modos incluidos en vivo: Mapa SP2 | Giroscopio (PFD) | Radar | Radar A-G | Reloj | Pista | Cámara Jugador")
            out_lines.append("")

        out_lines.append("=== CANALES CONFIGURABLES EN MULTI CONTROLADOR (sin reflashear) ===")
        if plan["output_summary"]:
            out_lines.extend("  " + s for s in plan["output_summary"])
        else:
            out_lines.append("  Listo para asignar en Multi Controlador: S1..S4 (Servos), L1..L4/B1..B16 (WS2812/LEDs), M1 (PWM), T1/T2 (Pantallas)")

        out_lines.append("")
        modo_in = "USB HID Gamepad + Serial BTN:x" if plan["use_hid"] else "Serial BTN:x"
        out_lines.append(f"=== BOTONES / ENTRADAS FÍSICAS ({modo_in}) ===")
        if plan["input_summary"]:
            out_lines.extend("  " + s for s in plan["input_summary"])
        else:
            out_lines.append("  (Sin botones extra seleccionados)")

        if plan["conflicts"]:
            out_lines.append("")
            out_lines.append("=== AVISOS DE PINES ===")
            out_lines.extend("  ⚠️ " + c for c in plan["conflicts"])

        self._set_textbox(self.up_preview, "\n".join(out_lines))

    def _up_log(self, text: str):
        def _do():
            self.up_console.configure(state="normal")
            self.up_console.insert("end", f"[{time.strftime('%H:%M:%S')}] {text}\n")
            self.up_console.see("end")
            self.up_console.configure(state="disabled")

        try:
            self.after(0, _do)
        except RuntimeError:
            pass

    def _start_upload(self):
        port = extract_com_port(self.up_port_var.get())
        if not port:
            self._up_log("⚠️ Selecciona un puerto COM válido (ej. COM12).")
            return
        board_label = self.up_board_var.get()
        fqbn = BOARD_TARGETS.get(board_label, "arduino:avr:leonardo")

        try:
            elems = self._upload_circuit_elements()
        except Exception as ex:
            self._up_log(f"❌ No se pudo cargar el perfil: {ex}")
            return

        extra_pins = self.up_extra_pins_var.get() if self.up_profile_var.get() != NO_INPUT_PROFILE_LABEL else ""
        chans = self._selected_board_channels()

        self.up_btn.configure(state="disabled", text="Compilando y subiendo preset…")

        def worker():
            try:
                self._up_log(f"Liberando puerto {port} si está en uso por la app…")
                if self.app_ctrl is not None:
                    self.app_ctrl.release_port_for_flash(port, True)
                else:
                    self.tm.pause_port(port, True)
                time.sleep(0.5)

                if not fqbn.startswith("esp32:"):
                    env_st = check_arduino_environment()
                    if not env_st["ready"]:
                        self._up_log("Faltan componentes de Arduino. Instalando antes de compilar…")
                        setup_arduino_environment(self._up_log)

                self._up_log(f"Preparando Preset Universal para {board_label}…")
                sketch_dir = prepare_universal_board_sketch(
                    fqbn=fqbn,
                    elementos_circuito_ui=elems,
                    extra_btn_pins=extra_pins,
                    telemetry_channels=chans,
                )
                compile_and_upload(sketch_dir, fqbn, port, self._up_log)
            except Exception as ex:
                self._up_log(f"❌ Error inesperado: {ex}")
            finally:
                time.sleep(0.8)
                if self.app_ctrl is not None:
                    self.app_ctrl.release_port_for_flash(port, False)
                else:
                    self.tm.pause_port(port, False)
                try:
                    self.after(0, lambda: self.up_btn.configure(state="normal", text="🚀 Configurar / Subir Preset a la Placa"))
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _build_ui(self):
        # --- 1. Telemetría en vivo + Modo Simulación ---
        top = make_card(self._cfg)
        top.pack(fill="x", padx=6, pady=(0, 10))

        top_hdr = ctk.CTkFrame(top, fg_color="transparent")
        top_hdr.pack(fill="x", padx=14, pady=(10, 6))
        ctk.CTkLabel(
            top_hdr,
            text="📡 TELEMETRÍA SIMPLEPLANES 2 (UDP 5555)",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(side="left")

        self.udp_lbl = ctk.CTkLabel(
            top_hdr,
            text="Esperando juego…",
            text_color=PALETTE["warning"],
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self.udp_lbl.pack(side="left", padx=16)

        self.sim_switch_var = ctk.BooleanVar(value=False)
        self.sim_switch = ctk.CTkSwitch(
            top_hdr,
            text="🧪 Simulador de Prueba (sin abrir el juego)",
            variable=self.sim_switch_var,
            command=self._toggle_sim,
        )
        self.sim_switch.pack(side="right")

        # Tira rápida de valores en vivo
        live_strip = ctk.CTkFrame(top, fg_color=PALETTE["bg_card_alt"], corner_radius=8)
        live_strip.pack(fill="x", padx=14, pady=(0, 10))

        self.live_lbls = {}
        items = [("Vel:", "km/h"), ("Alt:", "m"), ("Pitch:", "°"), ("Roll:", "°"), ("Tren:", ""), ("Park:", ""), ("VTOL:", "%")]
        for k, u in items:
            cell = ctk.CTkFrame(live_strip, fg_color="transparent")
            cell.pack(side="left", padx=12, pady=6)
            ctk.CTkLabel(cell, text=k, font=ctk.CTkFont(size=11, weight="bold"), text_color=PALETTE["text_secondary"]).pack(side="left")
            lbl = ctk.CTkLabel(cell, text=f"— {u}".strip(), font=ctk.CTkFont(size=12, family="Consolas", weight="bold"))
            lbl.pack(side="left", padx=(4, 0))
            self.live_lbls[k] = (lbl, u)

        # Panel de controles del simulador (oculto salvo cuando está activo)
        self.sim_panel = ctk.CTkFrame(top, fg_color=PALETTE["bg_card_alt"], corner_radius=8)
        self._build_sim_controls()

        # --- 2. Cuerpo principal: Izquierda (Placas + Botones Serial) | Derecha (Config placa) ---
        body = ctk.CTkFrame(self._cfg, fg_color="transparent")
        body.pack(fill="x", padx=6, pady=(0, 10))
        body.columnconfigure(1, weight=1)
        self._body_frame = body

        # Izquierda
        left = make_card(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self._left_card = left
        ctk.CTkLabel(left, text="Placas Arduino", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=14, pady=(12, 6))

        self.board_list = tk.Listbox(
            left,
            width=28,
            height=9,
            exportselection=False,
            bg=PALETTE["bg_card_alt"],
            fg=PALETTE["text_primary"],
            selectbackground=PALETTE["accent"],
            selectforeground="white",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            font=("Segoe UI", 10),
        )
        self.board_list.pack(fill="x", padx=14, pady=(0, 8))
        self.board_list.bind("<<ListboxSelect>>", self._on_select_board)

        btn_b = ctk.CTkFrame(left, fg_color="transparent")
        btn_b.pack(fill="x", padx=14, pady=(0, 10))
        ctk.CTkButton(btn_b, text="+ Añadir", width=110, command=self._add_board).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ctk.CTkButton(btn_b, text="Eliminar", width=90, fg_color=PALETTE["bg_card_alt"], hover_color=PALETTE["danger"], command=self._remove_board).pack(side="left", expand=True, fill="x", padx=(4, 0))

        # Mapeo de Botones Físicos (BTN:<id> -> Tecla o Variable)
        ctk.CTkLabel(left, text="Botones Físicos → Tecla / Variables", font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=14, pady=(6, 4))
        self.btn_status_lbl = ctk.CTkLabel(
            left,
            text=self.tm.last_btn_msg,
            text_color=PALETTE["text_secondary"],
            font=ctk.CTkFont(size=11),
            wraplength=250,
            justify="left",
        )
        self.btn_status_lbl.pack(anchor="w", padx=14, pady=(0, 6))

        self.bmap_list = tk.Listbox(
            left,
            width=32,
            height=5,
            exportselection=False,
            bg=PALETTE["bg_card_alt"],
            fg=PALETTE["text_primary"],
            selectbackground=PALETTE["accent"],
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            font=("Consolas", 10),
        )
        self.bmap_list.pack(fill="x", padx=14, pady=(0, 6))
        self.bmap_list.bind("<<ListboxSelect>>", self._on_select_button_map)

        bmap_ed = ctk.CTkFrame(left, fg_color="transparent")
        bmap_ed.pack(fill="x", padx=14, pady=(0, 4))
        self.bmap_id_entry = ctk.CTkEntry(bmap_ed, placeholder_text="ID (1)", width=55)
        self.bmap_id_entry.pack(side="left", padx=(0, 4))
        self.bmap_key_combo = ctk.CTkComboBox(bmap_ed, values=KEY_CHOICES, width=85)
        self.bmap_key_combo.set("G")
        self.bmap_key_combo.pack(side="left", padx=(0, 4))
        ctk.CTkButton(bmap_ed, text="✓ Tecla", width=56, fg_color=PALETTE["success"], command=self._upsert_button_map).pack(side="left", padx=(0, 4))
        ctk.CTkButton(bmap_ed, text="✕", width=32, fg_color=PALETTE["bg_card_alt"], hover_color=PALETTE["danger"], command=self._delete_button_map).pack(side="left")

        mode_row = ctk.CTkFrame(left, fg_color="transparent")
        mode_row.pack(fill="x", padx=14, pady=(2, 2))
        ctk.CTkLabel(mode_row, text="Modo:", width=45, anchor="w", font=ctk.CTkFont(size=11, weight="bold"), text_color=PALETTE["text_secondary"]).pack(side="left")
        mode_choices = list(BUTTON_MODES.keys())
        self.bmap_mode_combo = ctk.CTkComboBox(mode_row, values=mode_choices, width=205, state="readonly", command=self._on_bmap_mode_changed)
        self.bmap_mode_combo.set(mode_choices[0])
        self.bmap_mode_combo.pack(side="left", fill="x", expand=True)

        sync_row = ctk.CTkFrame(left, fg_color="transparent")
        sync_row.pack(fill="x", padx=14, pady=(2, 4))
        ctk.CTkLabel(sync_row, text="Sincro:", width=45, anchor="w", font=ctk.CTkFont(size=11, weight="bold"), text_color=PALETTE["text_secondary"]).pack(side="left")
        self.bmap_sync_combo = ctk.CTkComboBox(sync_row, values=SYNC_TELEMETRY_VARS, width=205, state="readonly")
        self.bmap_sync_combo.set(SYNC_TELEMETRY_VARS[0])
        self.bmap_sync_combo.configure(state="disabled")
        self.bmap_sync_combo.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(left, text="Variables (Preset en vivo):", font=ctk.CTkFont(size=11, weight="bold"), text_color=PALETTE["text_secondary"]).pack(anchor="w", padx=14, pady=(2, 2))
        var_ed = ctk.CTkFrame(left, fg_color="transparent")
        var_ed.pack(fill="x", padx=14, pady=(0, 14))
        var_choices = list(COCKPIT_VARIABLES.keys())
        self.bmap_var_combo = ctk.CTkComboBox(var_ed, values=var_choices, width=165, state="readonly")
        self.bmap_var_combo.set(var_choices[0])
        self.bmap_var_combo.pack(side="left", padx=(0, 4))
        ctk.CTkButton(var_ed, text="✓ Var", width=48, fg_color=PALETTE["accent"], command=self._upsert_button_variable).pack(side="left", padx=(0, 4))
        ctk.CTkButton(var_ed, text="▶", width=32, fg_color=PALETTE["bg_card_alt"], command=self._test_selected_variable).pack(side="left")

        # Derecha: Configuración de placa seleccionada
        right = make_card(body)
        right.grid(row=0, column=1, sticky="nsew")
        self._right_card = right

        hdr = ctk.CTkFrame(right, fg_color="transparent")
        hdr.pack(fill="x", padx=14, pady=(12, 6))
        self._hdr_frame = hdr

        hdr_row1 = ctk.CTkFrame(hdr, fg_color="transparent")
        hdr_row1.pack(fill="x")
        ctk.CTkLabel(hdr_row1, text="Nombre:").pack(side="left", padx=(0, 4))
        self.b_name_var = tk.StringVar()
        ctk.CTkEntry(hdr_row1, textvariable=self.b_name_var, width=140).pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkLabel(hdr_row1, text="COM:").pack(side="left", padx=(0, 4))
        self.b_port_var = tk.StringVar()
        self.b_port_combo = ctk.CTkComboBox(hdr_row1, variable=self.b_port_var, values=self._port_values(), width=145)
        self.b_port_combo.pack(side="left", padx=(0, 4))
        ctk.CTkButton(hdr_row1, text="↻", width=32, fg_color=PALETTE["bg_card_alt"], command=self._refresh_ports).pack(side="left", padx=(0, 8))

        ctk.CTkLabel(hdr_row1, text="Proto:").pack(side="left", padx=(0, 4))
        self.b_proto_var = tk.StringVar(value="KV")
        ctk.CTkComboBox(hdr_row1, variable=self.b_proto_var, values=["KV", "CSV"], width=62, state="readonly").pack(side="left")

        hdr_row2 = ctk.CTkFrame(right, fg_color="transparent")
        hdr_row2.pack(fill="x", padx=14, pady=(0, 8))
        self.board_conn_lbl = ctk.CTkLabel(hdr_row2, text="Estado: —", font=ctk.CTkFont(size=12, weight="bold"))
        self.board_conn_lbl.pack(side="left")

        ctk.CTkButton(
            hdr_row2,
            text="⬆️ Subir Código",
            width=120,
            fg_color=PALETTE["success"],
            hover_color=PALETTE["success_hover"],
            command=self.open_upload_tab,
        ).pack(side="right")
        ctk.CTkButton(hdr_row2, text="Aplicar / Conectar", width=130, fg_color=PALETTE["accent"], command=self._apply_board_header).pack(side="right", padx=(0, 6))

        # Tabla de canales
        tree_wrap = ctk.CTkFrame(right, fg_color="transparent")
        tree_wrap.pack(fill="x", padx=14, pady=(0, 8))

        cols = ("canal", "tipo", "variable", "pins", "p1", "p2", "inv", "valor")
        self.tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", height=7, style="DarkTelem.Treeview")
        headers = [
            ("canal", "Canal", 50),
            ("tipo", "Hardware", 175),
            ("variable", "Telemetría", 155),
            ("pins", "Pin(es)", 60),
            ("p1", "Min/Paso", 65),
            ("p2", "Max/Máx", 65),
            ("inv", "Inv", 38),
            ("valor", "En vivo", 75),
        ]
        for cid, title, w in headers:
            self.tree.heading(cid, text=title)
            self.tree.column(cid, width=w, minwidth=max(32, w // 2), stretch=True, anchor="center" if cid in ("canal", "pins", "p1", "p2", "inv", "valor") else "w")
        self.tree.pack(fill="x", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select_channel)

        # Editor de salidas
        ed = ctk.CTkFrame(right, fg_color=PALETTE["bg_card_alt"], corner_radius=8)
        ed.pack(fill="x", padx=14, pady=(0, 14))
        ed.columnconfigure((1, 3, 5), weight=1)
        self._ed_frame = ed

        ctk.CTkLabel(
            ed,
            text="Añadir / Editar Salida (clic en una fila arriba para cargar)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=PALETTE["text_secondary"],
        ).grid(row=0, column=0, columnspan=6, sticky="w", padx=12, pady=(8, 6))

        ctk.CTkLabel(ed, text="Canal:").grid(row=1, column=0, padx=(12, 4), pady=4, sticky="e")
        self.ch_id_var = tk.StringVar(value="B1")
        ctk.CTkComboBox(
            ed,
            variable=self.ch_id_var,
            values=[
                "L1", "L2", "L3", "L4",
                "S1", "S2", "S3", "S4", "M1", "M2", "M3", "M4", "D1", "D2",
                "B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8",
                "B9", "B10", "B11", "B12", "B13", "B14", "B15", "B16",
                "T1", "T2",
            ],
            width=75,
        ).grid(row=1, column=1, padx=4, pady=4, sticky="w")

        ctk.CTkLabel(ed, text="Tipo:").grid(row=1, column=2, padx=(10, 4), pady=4, sticky="e")
        self.ch_type_var = tk.StringVar(value=HW_TYPES[1])
        type_cb = ctk.CTkComboBox(ed, variable=self.ch_type_var, values=HW_TYPES, width=215, state="readonly", command=lambda _v: self._on_type_selected())
        type_cb.grid(row=1, column=3, padx=4, pady=4, sticky="w")

        ctk.CTkLabel(ed, text="Dato:").grid(row=1, column=4, padx=(10, 4), pady=4, sticky="e")
        self.ch_var_var = tk.StringVar(value="Tren Aterrizaje (0/1)")
        ctk.CTkComboBox(ed, variable=self.ch_var_var, values=VAR_NAMES, width=190, state="readonly", command=lambda _v: self._on_var_selected()).grid(row=1, column=5, padx=(4, 12), pady=4, sticky="w")

        ctk.CTkLabel(ed, text="Pin(es):").grid(row=2, column=0, padx=(12, 4), pady=4, sticky="e")
        self.ch_pins_var = tk.StringVar(value="7")
        ctk.CTkEntry(ed, textvariable=self.ch_pins_var, width=75).grid(row=2, column=1, padx=4, pady=4, sticky="w")

        self.lbl_p1 = ctk.CTkLabel(ed, text="Min/Paso:")
        self.lbl_p1.grid(row=2, column=2, padx=(10, 4), pady=4, sticky="e")
        self.ch_min_var = tk.StringVar(value="0.5")
        ctk.CTkEntry(ed, textvariable=self.ch_min_var, width=80).grid(row=2, column=3, padx=4, pady=4, sticky="w")

        self.lbl_p2 = ctk.CTkLabel(ed, text="Max:")
        self.lbl_p2.grid(row=2, column=4, padx=(10, 4), pady=4, sticky="e")
        self.ch_max_var = tk.StringVar(value="1")
        ctk.CTkEntry(ed, textvariable=self.ch_max_var, width=80).grid(row=2, column=5, padx=(4, 12), pady=4, sticky="w")

        self.ch_inv_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(ed, text="Invertir salida", variable=self.ch_inv_var).grid(row=3, column=0, columnspan=2, padx=12, pady=(6, 4), sticky="w")

        self.lbl_power = ctk.CTkLabel(ed, text="Potencia máx.:")
        self.lbl_power.grid(row=3, column=2, padx=(10, 4), pady=(6, 4), sticky="e")
        self.ch_power_var = tk.StringVar(value="50%")
        self.combo_power = ctk.CTkComboBox(
            ed,
            variable=self.ch_power_var,
            values=["10%", "20%", "30%", "40%", "50%", "60%", "70%", "80%", "90%", "100%"],
            width=90,
            state="disabled",
            command=lambda _v: self._update_range_hint(),
        )
        self.combo_power.grid(row=3, column=3, padx=4, pady=(6, 4), sticky="w")

        bf = ctk.CTkFrame(ed, fg_color="transparent")
        bf.grid(row=3, column=4, columnspan=2, padx=12, pady=(6, 4), sticky="e")
        ctk.CTkButton(bf, text="💾 Guardar Canal", fg_color=PALETTE["success"], hover_color=PALETTE["success_hover"], width=120, command=self._upsert_channel).pack(side="left", padx=4)
        ctk.CTkButton(bf, text="🗑️ Quitar Canal", fg_color=PALETTE["bg_card"], hover_color=PALETTE["danger"], width=110, command=self._delete_channel).pack(side="left", padx=4)

        self.lbl_ch_hint = ctk.CTkLabel(
            ed,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=PALETTE["text_muted"],
            anchor="w",
            justify="left",
            wraplength=680,
        )
        self.lbl_ch_hint.grid(row=4, column=0, columnspan=6, padx=12, pady=(0, 8), sticky="ew")
        for _v in (self.ch_min_var, self.ch_max_var, self.ch_type_var, self.ch_id_var, self.ch_inv_var, self.ch_power_var):
            _v.trace_add("write", lambda *_: self._update_range_hint())

        # --- 3. Pie: Perfiles + Guardar ---
        foot = make_card(self._cfg)
        foot.pack(fill="x", padx=6, pady=(0, 6))

        foot_in = ctk.CTkFrame(foot, fg_color="transparent")
        foot_in.pack(fill="x", padx=14, pady=10)
        ctk.CTkLabel(foot_in, text="Perfil Telemetría:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(0, 8))
        profiles = self._list_profiles()
        active_prof = str(self.tm.config.get("active_profile", "")).strip()
        self.profile_var = tk.StringVar(value=active_prof if active_prof in profiles else "")
        self.profile_combo = ctk.CTkComboBox(foot_in, variable=self.profile_var, values=profiles, width=200, state="readonly")
        self.profile_combo.pack(side="left", padx=(0, 6))
        ctk.CTkButton(foot_in, text="📂 Cargar", width=85, command=self._load_profile).pack(side="left", padx=3)
        ctk.CTkButton(
            foot_in,
            text="💾 Guardar",
            width=95,
            fg_color=PALETTE["success"],
            hover_color=PALETTE["success_hover"],
            command=self._save_profile,
        ).pack(side="left", padx=3)
        ctk.CTkButton(foot_in, text="Guardar Como…", width=115, fg_color=PALETTE["bg_card_alt"], command=self._save_profile_as).pack(side="left", padx=3)
        ctk.CTkButton(foot_in, text="Borrar", width=75, fg_color=PALETTE["bg_card_alt"], hover_color=PALETTE["danger"], command=self._delete_profile).pack(side="left", padx=3)

        ctk.CTkButton(
            foot_in,
            text="✅ Guardar Configuración Actual",
            fg_color=PALETTE["accent"],
            hover_color=PALETTE["accent_hover"],
            font=ctk.CTkFont(weight="bold"),
            command=self._save_all,
        ).pack(side="right")

    def _build_sim_controls(self):
        row1 = ctk.CTkFrame(self.sim_panel, fg_color="transparent")
        row1.pack(fill="x", padx=12, pady=(8, 4))

        def add_slider(parent, label, key, frm, to, initial):
            box = ctk.CTkFrame(parent, fg_color="transparent")
            box.pack(side="left", fill="x", expand=True, padx=4)
            lbl = ctk.CTkLabel(box, text=f"{label}: {initial:.0f}", font=ctk.CTkFont(size=11))
            lbl.pack(anchor="w")

            def on_chg(v):
                val = float(v)
                with self.tm.lock:
                    self.tm.sim_values[key] = val
                lbl.configure(text=f"{label}: {val:.0f}")

            s = ctk.CTkSlider(box, from_=frm, to=to, command=on_chg)
            s.set(initial)
            s.pack(fill="x")

        add_slider(row1, "Velocidad (km/h)", "speed_kmh", 0, 900, 320)
        add_slider(row1, "Altitud AGL (m)", "alt_agl", 0, 500, 150)
        add_slider(row1, "Heading (°)", "heading", 0, 359, 45)
        add_slider(row1, "Pitch (°)", "pitch", -45, 45, 0)
        add_slider(row1, "Acelerador (%)", "throttle_pct", 0, 100, 65)
        add_slider(row1, "Combustible (%)", "fuel_pct", 0, 100, 82)
        add_slider(row1, "VTOL (%)", "vtol", 0, 100, 0)

        row2 = ctk.CTkFrame(self.sim_panel, fg_color="transparent")
        row2.pack(fill="x", padx=12, pady=(2, 8))
        for label, key, default_on in [
            ("Tren Aterrizaje", "gear", True),
            ("Freno Parking", "park", False),
            ("En Tierra (WOW)", "wow", False),
            ("Auto-vuelo Mapa", "sim_fly", False),
        ]:
            var = tk.BooleanVar(value=default_on)

            def make_cb(k, v_var):
                def _cb():
                    with self.tm.lock:
                        self.tm.sim_values[k] = 1.0 if v_var.get() else 0.0
                return _cb

            ctk.CTkCheckBox(row2, text=label, variable=var, command=make_cb(key, var)).pack(side="left", padx=12)

    def _toggle_sim(self):
        enabled = bool(self.sim_switch_var.get())
        self.tm.sim_enabled = enabled
        if enabled:
            self.sim_panel.pack(fill="x", padx=14, pady=(0, 10))
        else:
            self.sim_panel.pack_forget()

    def _port_values(self) -> list[str]:
        ports = list_serial_ports_detailed()
        return [p["label"] for p in ports] if ports else ["COM25"]

    def _refresh_ports(self):
        self.b_port_combo.configure(values=self._port_values())

    def _refresh_board_list(self):
        self.board_list.delete(0, tk.END)
        for b in self.tm.config["arduinos"]:
            self.board_list.insert(tk.END, f"{b['name']} ({b['port'] or 'sin COM'})")
        if self.tm.config["arduinos"]:
            idx = min(self.selected_board_idx, len(self.tm.config["arduinos"]) - 1)
            self.board_list.selection_set(idx)

    def _load_board_into_ui(self, idx: int):
        if idx < 0 or idx >= len(self.tm.config["arduinos"]):
            return
        self.selected_board_idx = idx
        b = self.tm.config["arduinos"][idx]
        self.b_name_var.set(b["name"])
        self.b_port_var.set(b["port"])
        self.b_proto_var.set(b.get("protocol", "KV"))
        self._refresh_tree()
        if hasattr(self, "up_board_sel_combo"):
            self._update_upload_target()

    def _refresh_tree(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        if not self.tm.config["arduinos"]:
            return
        b = self.tm.config["arduinos"][self.selected_board_idx]
        w = self.tm.workers[self.selected_board_idx]
        with w.lock:
            vals = dict(w.last_values)
        for ch in b["channels"]:
            cid = ch["channel"]
            live_val = vals.get(cid, "—")
            if ch.get("type") in ("Ventilador / Motor (PWM 0-255)", "Ventilador / Motor HW-095 (L298N)") and isinstance(live_val, (int, float)):
                pct = int(round(max(0.0, min(255.0, float(live_val))) * 100.0 / 255.0))
                live_disp = f"{int(live_val)} ({pct}%)"
            else:
                live_disp = live_val
            self.tree.insert(
                "",
                tk.END,
                iid=cid,
                values=(
                    cid,
                    ch["type"],
                    ch["var"],
                    ch.get("pins", ""),
                    ch["min"],
                    ch["max"],
                    "Sí" if ch.get("invert") else "No",
                    live_disp,
                ),
            )

    def _on_select_board(self, _evt):
        sel = self.board_list.curselection()
        if sel:
            self._load_board_into_ui(sel[0])

    def _on_select_channel(self, _evt):
        sel = self.tree.selection()
        if not sel:
            return
        cid = sel[0]
        b = self.tm.config["arduinos"][self.selected_board_idx]
        legacy_map = {
            "Mapa Navegación TFT (ESP32 + GC9A01)": "Pantalla TFT — Mapa Navegación",
            'Pantalla TFT Redonda 1.28"': "Pantalla TFT — Reloj / Indicador (Dato)",
        }
        for ch in b["channels"]:
            if ch["channel"] == cid:
                t_disp = legacy_map.get(ch["type"], ch["type"])
                self.ch_id_var.set(ch["channel"])
                self.ch_type_var.set(t_disp)
                self.ch_var_var.set(ch["var"])
                self.ch_pins_var.set(ch.get("pins", ""))
                self.ch_min_var.set(str(ch["min"]))
                self.ch_max_var.set(str(ch["max"]))
                self.ch_inv_var.set(bool(ch.get("invert", False)))
                try:
                    pwr = int(round(max(10.0, min(100.0, float(ch.get("power_pct", 50.0))))))
                except (TypeError, ValueError):
                    pwr = 50
                pwr_snap = max(10, min(100, int(round(pwr / 10.0)) * 10))
                self.ch_power_var.set(f"{pwr_snap}%")
                self._update_param_labels(t_disp)
                break

    def _update_param_labels(self, t: str):
        labels = {
            "Tira LED (WS2812)": ("Cada (paso):", "Máx LEDs:"),
            "LED Botonera (ON/OFF)": ("Umbral:", "—:"),
            "LED WS2812 Individual (ON/OFF)": ("Umbral:", "Color (1-7):"),
            "Servo (0-180°)": ("Grados giro:", "Velocidad:"),
            "Ventilador / Motor (PWM 0-255)": ("Vel. 0% (Min):", "Vel. 100% (Max):"),
            "Ventilador / Motor HW-095 (L298N)": ("Vel. 0% (Min):", "Vel. 100% (Max):"),
            "Pantalla TFT — Mapa Navegación": ("Zoom m/px (0=auto):", "0=Rumbo / 1=Norte:"),
            "Pantalla TFT — Giroscopio / Horizonte (PFD)": ("—:", "—:"),
            "Pantalla TFT — Radar Táctico": ("Zoom m/px (0=auto):", "—:"),
            "Pantalla TFT — Radar Air-Ground (A-G)": ("Zoom m/px (0=auto):", "—:"),
            "Pantalla TFT — Reloj / Indicador (Dato)": ("Mín Reloj:", "Máx Reloj:"),
            "Pantalla TFT — Pista Aterrizaje (Runway)": ("Pista (0=Cercana):", "—:"),
            "Pantalla TFT — Cámara Otro Jugador": ("Avión (0=Mío, 1+=Otros):", "Vista (0=Orb/3+=C1/14=Map):"),
        }
        p1_txt, p2_txt = labels.get(t, ("Min:", "Max:"))
        self.lbl_p1.configure(text=p1_txt)
        self.lbl_p2.configure(text=p2_txt)
        if hasattr(self, "combo_power"):
            is_fan = t in ("Ventilador / Motor (PWM 0-255)", "Ventilador / Motor HW-095 (L298N)")
            self.combo_power.configure(state="readonly" if is_fan else "disabled")
        self._update_range_hint()

    def _update_range_hint(self):
        if not hasattr(self, "lbl_ch_hint"):
            return
        t = self.ch_type_var.get()
        if t not in ("Ventilador / Motor (PWM 0-255)", "Ventilador / Motor HW-095 (L298N)"):
            self.lbl_ch_hint.configure(text="")
            return
        try:
            vmin = float(self.ch_min_var.get().replace(",", "."))
            vmax = float(self.ch_max_var.get().replace(",", "."))
            span = (vmax - vmin) if abs(vmax - vmin) > 0.001 else 1.0
            inv = bool(self.ch_inv_var.get())
            pwr_str = str(self.ch_power_var.get() if hasattr(self, "ch_power_var") else "50%").replace("%", "").strip()
            pwr = max(10.0, min(100.0, float(pwr_str or 50.0)))
            max_pwm = 255.0 * (pwr / 100.0)
            min_spin = min(90.0, max_pwm * 0.85)
            pts = []
            raw_pts = (0.0, vmax * 0.25, vmax * 0.5, vmax) if abs(vmax - vmin) > 0.001 else (0.0, 25.0, 50.0, 100.0)
            for test_v in raw_pts:
                norm = max(0.0, min(1.0, (test_v - vmin) / span))
                if inv:
                    norm = 1.0 - norm
                if norm <= 0.005:
                    pct = 0
                else:
                    pwm = min_spin + norm * max(0.0, max_pwm - min_spin)
                    pct = int(round(pwm * 100.0 / 255.0))
                pts.append(f"{test_v:g}→{pct}%")
            pin_note = "Pines HW-095: ENA,IN1,IN2 (ej. 9,7,8; quita jumper ENA)" if "HW-095" in t else "Pin PWM (ej. 5, 6 o 9 en Pro Micro)"
            warn_txt = "  ⚠️ <40% puede causar cortes en ventiladores 12V PC" if (pwr < 40.0 and "HW-095" in t) else ""
            self.lbl_ch_hint.configure(text=f"💡 {pin_note} | Pot. máx: {int(pwr)}% | Rango ({vmin:g}–{vmax:g}): " + "  ·  ".join(pts) + warn_txt)
        except Exception:
            self.lbl_ch_hint.configure(text="💡 Indica Min (0% ventilador), Max (100% rango) y Potencia máx. (%).")

    def _on_var_selected(self):
        t = self.ch_type_var.get()
        if t not in ("Ventilador / Motor (PWM 0-255)", "Ventilador / Motor HW-095 (L298N)"):
            return
        vname = self.ch_var_var.get()
        if "(%)" in vname:
            self.ch_min_var.set("0")
            self.ch_max_var.set("100")
        elif "RPM" in vname:
            self.ch_min_var.set("0")
            self.ch_max_var.set("10000")
        elif "(km/h)" in vname:
            self.ch_min_var.set("0")
            self.ch_max_var.set("500")
        elif "(nudos)" in vname or "(mph)" in vname:
            self.ch_min_var.set("0")
            self.ch_max_var.set("300")
        elif "(m/s)" in vname:
            self.ch_min_var.set("0")
            self.ch_max_var.set("150")
        self._update_range_hint()

    def _on_type_selected(self):
        t = self.ch_type_var.get()
        self._update_param_labels(t)
        boards = self.tm.config.get("arduinos", [])
        b_cur = boards[min(self.selected_board_idx, len(boards) - 1)] if boards else {}
        bname_u = b_cur.get("name", "").upper()
        port_det = detect_board_name_from_port(b_cur.get("port", "")) or ""

        if t == "LED WS2812 Individual (ON/OFF)":
            cur_ch = self.ch_id_var.get().strip().upper()
            if cur_ch.startswith("B") and cur_ch[1:].isdigit():
                led_n = cur_ch[1:]
                cid = cur_ch
            else:
                cid = "B1"
                led_n = "1"
            self.ch_id_var.set(cid)
            self.ch_pins_var.set(f"8,{led_n}")
            self.ch_min_var.set("0.5")
            self.ch_max_var.set("1")
            return
        if t == "Servo (0-180°)":
            cur_ch = self.ch_id_var.get().strip().upper()
            cid = cur_ch if cur_ch in ("S1", "S2", "S3", "S4") else "S1"
            chans = self._selected_board_channels()
            has_tft = any(
                ("Mapa Navegación TFT" in str(c.get("type", "")) or str(c.get("type", "")).startswith("Pantalla TFT —"))
                for c in chans
            )
            if "S3" in bname_u or "S3" in port_det:
                pin_map = {"S1": "4", "S2": "5", "S3": "6", "S4": "1"}
            elif "ESP32" in bname_u or "ESP32" in port_det or has_tft:
                pin_map = {"S1": "13", "S2": "14", "S3": "27", "S4": "26"}
            else:
                pin_map = {"S1": "9", "S2": "10", "S3": "11", "S4": "12"}
            self.ch_id_var.set(cid)
            self.ch_pins_var.set(pin_map.get(cid, "9"))
            self.ch_min_var.set("180")
            self.ch_max_var.set("100")
            return

        if t == "Tira LED (WS2812)":
            cur_ch = self.ch_id_var.get().strip().upper()
            cid = cur_ch if cur_ch in ("L1", "L2", "L3", "L4") else "L1"
            self.ch_id_var.set(cid)
            self.ch_pins_var.set("8" if cid == "L1" else "15")
            self.ch_min_var.set("100")
            self.ch_max_var.set("15")
            return
        if t in ("Ventilador / Motor (PWM 0-255)", "Ventilador / Motor HW-095 (L298N)"):
            cur_ch = self.ch_id_var.get().strip().upper()
            cid = cur_ch if cur_ch in ("M1", "M2", "M3", "M4") else "M1"
            if t == "Ventilador / Motor HW-095 (L298N)":
                pins = {"M1": "5,7,8", "M2": "6,4,2", "M3": "3,14,15", "M4": "9,16,10"}[cid]
            else:
                pins = {"M1": "5", "M2": "6", "M3": "3", "M4": "9"}[cid]
            var_def = {
                "M1": "Viento Frontal — Vel.+Dir. (km/h)",
                "M2": "Viento Derecha — Vel.+Dir. (km/h)",
                "M3": "Viento Trasero — Vel.+Dir. (km/h)",
                "M4": "Viento Izquierda — Vel.+Dir. (km/h)",
            }[cid]
            self.ch_id_var.set(cid)
            self.ch_var_var.set(var_def)
            self.ch_pins_var.set(pins)
            self.ch_min_var.set("0")
            self.ch_max_var.set("500")
            self.ch_power_var.set("50%")
            return
        tft_pins_def = "12,11,10,9,8,7" if ("S3" in bname_u or "S3" in port_det) else "18,23,5,16,17,4"
        cur_ch = self.ch_id_var.get().strip().upper()
        t_cid = cur_ch if cur_ch in ("T1", "T2") else "T1"
        presets = {
            "Tira LED (WS2812)": ("L1", "15", "100", "15"),
            "LED Botonera (ON/OFF)": ("B1", "7", "0.5", "1"),
            "Ventilador / Motor (PWM 0-255)": ("M1", "5", "0", "1000"),
            "Ventilador / Motor HW-095 (L298N)": ("M1", "5,7,8", "0", "1000"),
            "Pantalla TM1637 (6 dígitos)": ("D1", "3,4", "0", "0"),
            "Pantalla TFT — Mapa Navegación": (t_cid, tft_pins_def, "30", "0"),
            "Pantalla TFT — Giroscopio / Horizonte (PFD)": (t_cid, tft_pins_def, "0", "0"),
            "Pantalla TFT — Radar Táctico": (t_cid, tft_pins_def, "60", "0"),
            "Pantalla TFT — Radar Air-Ground (A-G)": (t_cid, tft_pins_def, "60", "0"),
            "Pantalla TFT — Reloj / Indicador (Dato)": (t_cid, tft_pins_def, "0", "500"),
            "Pantalla TFT — Pista Aterrizaje (Runway)": (t_cid, tft_pins_def, "0", "0"),
            "Pantalla TFT — Cámara Otro Jugador": (t_cid, tft_pins_def, "0", "0"),
        }
        if t in presets:
            cid, pins, p1, p2 = presets[t]
            self.ch_id_var.set(cid)
            self.ch_pins_var.set(pins)
            self.ch_min_var.set(p1)
            self.ch_max_var.set(p2)

    # --- Botones Serial, Modos y Variables ---
    def _on_bmap_mode_changed(self, _choice=None):
        mode_code = BUTTON_MODES.get(self.bmap_mode_combo.get(), "pulse")
        self.bmap_sync_combo.configure(state="readonly" if mode_code in ("sync", "sync_inv") else "disabled")

    def _on_select_button_map(self, _event=None):
        sel = self.bmap_list.curselection()
        if not sel:
            return
        line = self.bmap_list.get(sel[0])
        bid = line.split("→")[0].replace("BTN:", "").strip()
        bmap = self.tm.config.get("button_map", {})
        if bid not in bmap:
            return
        entry = normalize_button_entry(bmap[bid])
        self.bmap_id_entry.delete(0, tk.END)
        self.bmap_id_entry.insert(0, bid)
        act = entry["action"]
        if act.startswith("ACT:"):
            lbl = VARIABLE_CODE_TO_LABEL.get(act)
            if lbl:
                self.bmap_var_combo.set(lbl)
        elif act:
            self.bmap_key_combo.set(act)
        mode_lbl = BUTTON_MODE_CODE_TO_LABEL.get(entry["mode"], list(BUTTON_MODES.keys())[0])
        self.bmap_mode_combo.set(mode_lbl)
        if entry["sync_var"] and entry["sync_var"] in SYNC_TELEMETRY_VARS:
            self.bmap_sync_combo.set(entry["sync_var"])
        self._on_bmap_mode_changed()

    def _refresh_button_map_list(self):
        self.bmap_list.delete(0, tk.END)
        bmap = self.tm.config.get("button_map", {})
        for k in sorted(bmap.keys(), key=lambda x: (len(x), x)):
            entry = normalize_button_entry(bmap[k])
            act = entry["action"]
            mode = entry["mode"]
            sv = entry["sync_var"] or "Tren Aterrizaje (0/1)"
            sv_short = sv.split("(")[0].strip()
            mode_tag = {
                "pulse": "Pulso",
                "toggle": "Toggle",
                "hold": "Hold",
                "sync": f"Sincro:{sv_short}",
                "sync_inv": f"SincroInv:{sv_short}",
            }.get(mode, mode)
            if act.startswith("ACT:"):
                lbl = VARIABLE_CODE_TO_LABEL.get(act, act)
                self.bmap_list.insert(tk.END, f"BTN:{k:<3} → [{mode_tag}] Var: {lbl}")
            else:
                self.bmap_list.insert(tk.END, f"BTN:{k:<3} → [{mode_tag}] '{act}'")

    def _build_bmap_value(self, action_str: str):
        mode_code = BUTTON_MODES.get(self.bmap_mode_combo.get(), "pulse")
        if mode_code == "pulse":
            return action_str
        sync_var = self.bmap_sync_combo.get().strip() if mode_code in ("sync", "sync_inv") else ""
        return {"action": action_str, "mode": mode_code, "sync_var": sync_var}

    def _upsert_button_map(self):
        bid = self.bmap_id_entry.get().strip()
        key = self.bmap_key_combo.get().strip()
        if not bid or not key:
            return
        if key != HID_ONLY_ACTION:
            key = key.upper()
        bmap = dict(self.tm.config.get("button_map", {}))
        bmap[bid] = self._build_bmap_value(key)
        self.tm.update_button_map(bmap)
        self._refresh_button_map_list()

    def _upsert_button_variable(self):
        bid = self.bmap_id_entry.get().strip()
        var_label = self.bmap_var_combo.get().strip()
        code = COCKPIT_VARIABLES.get(var_label)
        if not bid or not code:
            return
        bmap = dict(self.tm.config.get("button_map", {}))
        bmap[bid] = self._build_bmap_value(code)
        self.tm.update_button_map(bmap)
        self._refresh_button_map_list()

    def _test_selected_variable(self):
        var_label = self.bmap_var_combo.get().strip()
        code = COCKPIT_VARIABLES.get(var_label)
        if not code:
            return
        desc = self.tm.execute_variable_action(code)
        with self.tm.lock:
            self.tm.last_btn_msg = f"[Prueba UI] → {desc}"

    def _delete_button_map(self):
        sel = self.bmap_list.curselection()
        if not sel:
            return
        line = self.bmap_list.get(sel[0])
        bid = line.split("→")[0].replace("BTN:", "").strip()
        bmap = dict(self.tm.config.get("button_map", {}))
        bmap.pop(bid, None)
        self.tm.update_button_map(bmap)
        self._refresh_button_map_list()

    # --- Perfiles ---
    def _list_profiles(self) -> list[str]:
        pdir = get_profiles_dir()
        if not os.path.exists(pdir):
            return []
        return sorted(f[:-5] for f in os.listdir(pdir) if f.endswith(".json"))

    def _write_profile(self, name: str):
        self._apply_board_header()
        pdir = get_profiles_dir()
        os.makedirs(pdir, exist_ok=True)
        self.tm.config["active_profile"] = name
        save_config(self.tm.config)
        path = os.path.join(pdir, f"{name}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.tm.config, f, indent=2, ensure_ascii=False)
        self.profile_combo.configure(values=self._list_profiles())
        self.profile_var.set(name)

    def _save_profile(self):
        name = self.profile_var.get().strip()
        if not name:
            self._save_profile_as()
            return
        self._write_profile(name)
        messagebox.showinfo("Perfil actualizado", f"Perfil '{name}' actualizado correctamente.")

    def _save_profile_as(self):
        cur = self.profile_var.get().strip()
        name = simpledialog.askstring(
            "Guardar Perfil de Telemetría",
            "Nombre del perfil (ej. Caza_Jet, Helice):",
            initialvalue=cur,
        )
        if not name:
            return
        name = "".join(c for c in name.strip() if c.isalnum() or c in ("-", "_", " "))
        if not name:
            return
        self._write_profile(name)
        messagebox.showinfo("Perfil guardado", f"Perfil '{name}' guardado correctamente.")

    def _load_profile(self):
        name = self.profile_var.get()
        if not name:
            return
        path = os.path.join(get_profiles_dir(), f"{name}.json")
        if not os.path.exists(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and "arduinos" in data:
                data.setdefault("button_map", {})
                data.setdefault("btn_led_map", {})
                data["active_profile"] = name
                self.tm.config = data
                save_config(self.tm.config)
                self.tm.sync_workers()
                self.selected_board_idx = 0
                self._refresh_board_list()
                self._load_board_into_ui(0)
                self._refresh_button_map_list()
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo cargar el perfil: {e}")

    def _delete_profile(self):
        name = self.profile_var.get()
        if not name:
            return
        path = os.path.join(get_profiles_dir(), f"{name}.json")
        if os.path.exists(path):
            os.remove(path)
        if self.tm.config.get("active_profile") == name:
            self.tm.config.pop("active_profile", None)
            save_config(self.tm.config)
        self.profile_combo.configure(values=self._list_profiles())
        self.profile_var.set("")

    # --- Placas y canales ---
    def _add_board(self):
        n = len(self.tm.config["arduinos"]) + 1
        ports = [p["device"] for p in list_serial_ports_detailed()]
        used = {
            extract_com_port(b.get("port", "")).upper()
            for b in self.tm.config["arduinos"]
            if b.get("port")
        }
        free = [p for p in ports if p.upper() not in used]
        port = free[0] if free else ""
        new_b = {"name": f"Arduino {n}", "port": port, "protocol": "KV", "channels": []}
        self.tm.config["arduinos"].append(new_b)
        self.tm.sync_workers()
        self.selected_board_idx = len(self.tm.config["arduinos"]) - 1
        self._refresh_board_list()
        self._load_board_into_ui(self.selected_board_idx)
        save_config(self.tm.config)

    def _remove_board(self):
        if len(self.tm.config["arduinos"]) <= 1:
            messagebox.showwarning("Aviso", "Debe haber al menos una placa configurada.")
            return
        idx = self.selected_board_idx
        del self.tm.config["arduinos"][idx]
        self.tm.sync_workers()
        self.selected_board_idx = max(0, idx - 1)
        self._refresh_board_list()
        self._load_board_into_ui(self.selected_board_idx)
        save_config(self.tm.config)

    def _apply_board_header(self):
        if not self.tm.config["arduinos"]:
            return
        idx = self.selected_board_idx
        b = self.tm.config["arduinos"][idx]
        raw_port = self.b_port_var.get().strip()
        new_port = extract_com_port(raw_port) if raw_port else ""
        if new_port:
            for i, other in enumerate(self.tm.config["arduinos"]):
                if i != idx and extract_com_port(other.get("port", "")).upper() == new_port.upper():
                    messagebox.showwarning(
                        "Puerto COM duplicado",
                        f"El puerto {new_port} ya está asignado a '{other['name']}'.\n"
                        "Cada placa necesita un puerto COM distinto para no provocar cortes ni parpadeos.",
                    )
                    return
        b["name"] = self.b_name_var.get().strip() or b["name"]
        b["port"] = new_port
        b["protocol"] = self.b_proto_var.get() or "KV"
        self.b_port_var.set(b["port"])
        self.tm.workers[idx].update_config(b, self.tm.config.get("button_map", {}))
        self._refresh_board_list()
        save_config(self.tm.config)

    def _upsert_channel(self):
        cid = self.ch_id_var.get().strip().upper()
        if not cid:
            return
        try:
            p1 = float(self.ch_min_var.get())
            p2 = float(self.ch_max_var.get())
        except ValueError:
            messagebox.showerror("Error", "Min/Paso y Max deben ser números.")
            return
        new_ch = {
            "channel": cid,
            "type": self.ch_type_var.get(),
            "var": self.ch_var_var.get(),
            "pins": self.ch_pins_var.get().strip(),
            "min": p1,
            "max": p2,
            "invert": bool(self.ch_inv_var.get()),
        }
        if new_ch["type"] in ("Ventilador / Motor (PWM 0-255)", "Ventilador / Motor HW-095 (L298N)"):
            try:
                pwr_val = max(10.0, min(100.0, float(str(self.ch_power_var.get()).replace("%", "").strip())))
            except (TypeError, ValueError):
                pwr_val = 50.0
            new_ch["power_pct"] = pwr_val
        b = self.tm.config["arduinos"][self.selected_board_idx]
        for i, ch in enumerate(b["channels"]):
            if ch["channel"] == cid:
                b["channels"][i] = new_ch
                break
        else:
            b["channels"].append(new_ch)
        self.tm.workers[self.selected_board_idx].update_config(b, self.tm.config.get("button_map", {}))
        save_config(self.tm.config)
        self._refresh_tree()

    def _delete_channel(self):
        sel = self.tree.selection()
        if not sel:
            return
        cid = sel[0]
        b = self.tm.config["arduinos"][self.selected_board_idx]
        b["channels"] = [c for c in b["channels"] if c["channel"] != cid]
        self.tm.workers[self.selected_board_idx].update_config(b, self.tm.config.get("button_map", {}))
        save_config(self.tm.config)
        self._refresh_tree()

    def _save_all(self):
        self._apply_board_header()
        save_config(self.tm.config)
        messagebox.showinfo("Guardado", f"Configuración guardada en:\n{get_config_path()}")

    def refresh_data(self, udp_text: str, udp_col: str):
        self.udp_lbl.configure(text=udp_text, text_color=status_color(udp_col))
        fields = self.tm.get_active_fields()
        if fields is not None:
            vals = [
                f"{parse_float(fields, 3, 3.6):.1f}",
                f"{parse_float(fields, 41, 1.0):.1f}",
                f"{parse_float(fields, 5, 1.0):.1f}",
                f"{parse_float(fields, 6, 1.0):.1f}",
                "ON" if parse_float(fields, 36, 1.0) >= 0.5 else "OFF",
                "ON" if parse_float(fields, 37, 1.0) >= 0.5 else "OFF",
                f"{parse_float(fields, 38, 100.0):.0f}",
            ]
            for (_, (lbl, u)), v in zip(self.live_lbls.items(), vals):
                lbl.configure(text=f"{v} {u}".strip())

        if self.tm.workers:
            w = self.tm.workers[self.selected_board_idx]
            with w.lock:
                st, col = w.status, w.color
                vals = dict(w.last_values)
            self.board_conn_lbl.configure(text=f"Estado: {st}", text_color=status_color(col))
            b_cur = self.tm.config["arduinos"][self.selected_board_idx] if self.selected_board_idx < len(self.tm.config["arduinos"]) else {}
            ch_types = {c.get("channel"): c.get("type", "") for c in b_cur.get("channels", [])}
            for cid in self.tree.get_children():
                if cid in vals:
                    v_live = vals[cid]
                    if ch_types.get(cid) in ("Ventilador / Motor (PWM 0-255)", "Ventilador / Motor HW-095 (L298N)") and isinstance(v_live, (int, float)):
                        pct = int(round(max(0.0, min(255.0, float(v_live))) * 100.0 / 255.0))
                        self.tree.set(cid, "valor", f"{int(v_live)} ({pct}%)")
                    else:
                        self.tree.set(cid, "valor", v_live)

        with self.tm.lock:
            btn_msg = self.tm.last_btn_msg
        self.btn_status_lbl.configure(text=btn_msg)

    def update_responsive_layout(self, win_w: int):
        if not hasattr(self, "_body_frame"):
            return
        sb_w = 0
        if self.app_ctrl is not None and getattr(self.app_ctrl, "sidebar_visible", True):
            sb_w = 64 if getattr(self.app_ctrl, "sidebar_collapsed", False) else 236
        avail = max(360, win_w - sb_w)
        want_stack = avail < 940
        if want_stack != self._body_stacked:
            self._body_stacked = want_stack
            if want_stack:
                self._body_frame.columnconfigure(0, weight=1)
                self._body_frame.columnconfigure(1, weight=0)
                self._left_card.grid_configure(row=0, column=0, padx=0, pady=(0, 10))
                self._right_card.grid_configure(row=1, column=0)
            else:
                self._body_frame.columnconfigure(0, weight=0)
                self._body_frame.columnconfigure(1, weight=1)
                self._left_card.grid_configure(row=0, column=0, padx=(0, 10), pady=0)
                self._right_card.grid_configure(row=0, column=1)
        if hasattr(self, "lbl_ch_hint"):
            self.lbl_ch_hint.configure(wraplength=max(360, avail - 80))

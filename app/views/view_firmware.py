"""Vista unificada del Programador de Firmware (Preset automático según Placa)."""

import threading
import time
import tkinter as tk
import customtkinter as ctk

from app.arduino_manager import (
    BOARD_TARGETS,
    CURRENT_CIRCUIT_LABEL,
    NO_INPUT_PROFILE_LABEL,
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
from app.map_exporter import get_map_export_status, sync_map_header_to_project
from app.ui_theme import PALETTE, make_card


class FirmwareView(ctk.CTkFrame):
    """Graba automáticamente el Preset Universal según la Placa elegida."""

    def __init__(self, parent, app_ctrl):
        super().__init__(parent, fg_color="transparent")
        self.app_ctrl = app_ctrl
        self._build_ui()
        self.refresh_ports()
        self.refresh_choices()

    def _build_ui(self):
        card = make_card(self)
        card.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        ctk.CTkLabel(
            card,
            text="💻 PROGRAMADOR POR PLACA (PRESET UNIVERSAL)",
            font=ctk.CTkFont(size=17, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            card,
            text=(
                "Selecciona únicamente tu Placa y Puerto COM para dejarla lista. Luego podrás configurar qué hace cada salida "
                "(Mapa, Giroscopio, Radar, Reloj, Pista, Cámara Jugador, Servos, LEDs WS2812, PWM, TM1637) en vivo desde 'Multi Controlador'."
            ),
            font=ctk.CTkFont(size=12),
            text_color=PALETTE["text_secondary"],
            wraplength=860,
            justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 14))

        form = ctk.CTkFrame(card, fg_color=PALETTE["bg_card_alt"], corner_radius=8)
        form.pack(fill="x", padx=20, pady=(0, 14))
        form.columnconfigure(1, weight=1)

        # Puerto COM (auto-detecta la placa al elegirlo)
        ctk.CTkLabel(form, text="Puerto COM:", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, padx=14, pady=(12, 6), sticky="w"
        )
        self.port_var = tk.StringVar()
        self.combo_port = ctk.CTkComboBox(form, variable=self.port_var, values=[], command=self._on_port_changed)
        self.combo_port.grid(row=0, column=1, padx=(4, 6), pady=(12, 6), sticky="ew")
        ctk.CTkButton(
            form,
            text="↻ Actualizar Puertos",
            width=155,
            fg_color=PALETTE["bg_card"],
            command=self.refresh_ports,
        ).grid(row=0, column=2, padx=(0, 14), pady=(12, 6))

        # Placa destino
        ctk.CTkLabel(form, text="Placa Arduino / ESP32:", font=ctk.CTkFont(weight="bold")).grid(
            row=1, column=0, padx=14, pady=6, sticky="w"
        )
        board_names = list(BOARD_TARGETS.keys())
        self.board_var = tk.StringVar(value=board_names[0])
        self.combo_board = ctk.CTkComboBox(
            form,
            variable=self.board_var,
            values=board_names,
            state="readonly",
            command=self._on_board_changed,
        )
        self.combo_board.grid(row=1, column=1, columnspan=2, padx=(4, 14), pady=6, sticky="ew")

        self.lbl_preset_desc = ctk.CTkLabel(
            form,
            text="✓ " + get_board_preset_description(board_names[0]),
            font=ctk.CTkFont(size=11),
            text_color=PALETTE["accent"],
            anchor="w",
            justify="left",
            wraplength=760,
        )
        self.lbl_preset_desc.grid(row=2, column=1, columnspan=2, padx=(4, 14), pady=(0, 6), sticky="w")

        # Perfil de Botones del Diseñador (opcional, por si lleva botones físicos soldados)
        ctk.CTkLabel(form, text="Botones Entrada (opcional):", font=ctk.CTkFont(weight="bold")).grid(
            row=3, column=0, padx=14, pady=(6, 12), sticky="w"
        )
        self.profile_var = tk.StringVar(value=NO_INPUT_PROFILE_LABEL)
        self.combo_profile = ctk.CTkComboBox(
            form,
            variable=self.profile_var,
            values=[NO_INPUT_PROFILE_LABEL],
            state="readonly",
        )
        self.combo_profile.grid(row=3, column=1, padx=(4, 6), pady=(6, 12), sticky="ew")
        ctk.CTkButton(
            form,
            text="↻ Actualizar Perfiles",
            width=155,
            fg_color=PALETTE["bg_card"],
            command=self.refresh_choices,
        ).grid(row=3, column=2, padx=(0, 14), pady=(6, 12))

        # Botones acción
        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(0, 12))
        self.btn_flash = ctk.CTkButton(
            btns,
            text="🚀 Configurar / Grabar Preset de Placa",
            fg_color=PALETTE["accent"],
            hover_color=PALETTE["accent_hover"],
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self.start_flash,
        )
        self.btn_flash.pack(side="left", padx=(0, 10))

        self.btn_install_deps = ctk.CTkButton(
            btns,
            text="⚙️ Instalar / Verificar Core AVR y Librerías",
            fg_color=PALETTE["bg_card_alt"],
            height=40,
            command=self.install_deps_only,
        )
        self.btn_install_deps.pack(side="left", padx=(0, 10))

        self.btn_sync_map = ctk.CTkButton(
            btns,
            text="🗺️ Sincronizar Mapa SP2 → ESP32",
            fg_color=PALETTE["bg_card_alt"],
            height=40,
            command=self.sync_sp2_map,
        )
        self.btn_sync_map.pack(side="left")

        self.txt_consola = ctk.CTkTextbox(card, font=ctk.CTkFont(family="Consolas", size=12))
        self.txt_consola.pack(fill="both", expand=True, padx=20, pady=(0, 18))
        self.txt_consola.insert("0.0", "Consola lista. Elige tu Puerto COM y Placa para grabar su Preset Universal.\n")
        self.txt_consola.configure(state="disabled")

    def refresh_choices(self):
        prof_opts = [NO_INPUT_PROFILE_LABEL, CURRENT_CIRCUIT_LABEL] + list_circuit_profiles()
        self.combo_profile.configure(values=prof_opts)
        if self.profile_var.get() not in prof_opts:
            self.profile_var.set(NO_INPUT_PROFILE_LABEL)
        self._on_board_changed(self.board_var.get())

    def _on_board_changed(self, board_name: str):
        self.lbl_preset_desc.configure(text="✓ " + get_board_preset_description(board_name))

    def _on_port_changed(self, choice: str):
        det = detect_board_name_from_port(choice)
        if det:
            self.board_var.set(det)
            self._on_board_changed(det)

    def refresh_ports(self):
        ports = list_serial_ports_detailed()
        labels = [p["label"] for p in ports]
        self.combo_port.configure(values=labels or ["COM12"])
        if labels:
            cur = extract_com_port(self.port_var.get())
            match = next((p["label"] for p in ports if p["device"] == cur), None)
            chosen = match or labels[0]
            self.port_var.set(chosen)
            self._on_port_changed(chosen)
        elif not self.port_var.get():
            self.port_var.set("COM12")

    def log_consola(self, texto: str):
        try:
            self.after(0, self._append_log, texto)
        except RuntimeError:
            pass

    def _append_log(self, texto: str):
        self.txt_consola.configure(state="normal")
        self.txt_consola.insert("end", f"[{time.strftime('%H:%M:%S')}] {texto}\n")
        self.txt_consola.see("end")
        self.txt_consola.configure(state="disabled")

    def install_deps_only(self):
        self.btn_flash.configure(state="disabled")
        self.btn_install_deps.configure(state="disabled")

        def worker():
            self.log_consola("Verificando entorno Arduino…")
            setup_arduino_environment(self.log_consola)
            try:
                self.after(0, self._restore_buttons)
            except RuntimeError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def sync_sp2_map(self):
        st = get_map_export_status()
        self.log_consola(st["message"])
        if not st["exists"]:
            return
        ok, msg = sync_map_header_to_project()
        self.log_consola(("✅ " if ok else "⚠️ ") + msg)

    def _restore_buttons(self):
        self.btn_flash.configure(state="normal", text="🚀 Configurar / Grabar Preset de Placa")
        self.btn_install_deps.configure(state="normal")

    def _matching_telem_channels(self, port: str) -> list[dict] | None:
        tm = getattr(self.app_ctrl, "tm", None)
        if tm is None:
            return None
        for b in tm.config.get("arduinos", []):
            if extract_com_port(b.get("port", "")) == port:
                return list(b.get("channels", []))
        return None

    def start_flash(self):
        port = extract_com_port(self.port_var.get())
        if not port:
            self.log_consola("⚠️ Selecciona o escribe un puerto COM válido (ej. COM12).")
            return
        board_label = self.board_var.get()
        fqbn = BOARD_TARGETS.get(board_label, "arduino:avr:leonardo")
        prof = self.profile_var.get()
        telem_channels = self._matching_telem_channels(port)

        self.btn_flash.configure(state="disabled", text="Compilando y grabando…")
        self.btn_install_deps.configure(state="disabled")

        def worker():
            try:
                self.log_consola(f"Liberando puerto {port} si está en uso por la app…")
                self.app_ctrl.release_port_for_flash(port, True)
                time.sleep(0.5)

                if not fqbn.startswith("esp32:"):
                    env_st = check_arduino_environment()
                    if not env_st["ready"]:
                        self.log_consola("Faltan componentes de Arduino. Instalando automáticamente antes de compilar…")
                        setup_arduino_environment(self.log_consola)

                elems = []
                if prof == CURRENT_CIRCUIT_LABEL:
                    elems = self.app_ctrl.get_circuit_elements()
                elif prof != NO_INPUT_PROFILE_LABEL:
                    elems = load_circuit_profile_elements(prof)

                self.log_consola(f"Preparando Preset Universal para {board_label}…")
                sketch_dir = prepare_universal_board_sketch(
                    fqbn=fqbn,
                    elementos_circuito_ui=elems,
                    telemetry_channels=telem_channels,
                )
                compile_and_upload(sketch_dir, fqbn, port, self.log_consola)
            except Exception as ex:
                self.log_consola(f"❌ Error inesperado: {ex}")
            finally:
                time.sleep(0.8)
                self.app_ctrl.release_port_for_flash(port, False)
                try:
                    self.after(0, self._restore_buttons)
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

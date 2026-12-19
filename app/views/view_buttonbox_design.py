"""Vistas de Diseño de Circuito (Button Box) y Plantilla de Soldadura / Pinout."""

import json
import os
import re
import tkinter as tk
from tkinter import messagebox, ttk
import customtkinter as ctk
from PIL import Image, ImageTk

from app.paths import get_data_dir, get_resource_path
from app.ui_theme import PALETTE, make_card

PINES_HARDWARE_BASE = [
    {"pin": "Pin A0", "funcion": "Eje 1 (A0)"},
    {"pin": "Pin A1", "funcion": "Eje 2 (A1)"},
    {"pin": "Pin A2", "funcion": "Eje 3 (A2)"},
    {"pin": "Pin A3", "funcion": "Eje 4 (A3)"},
    {"pin": "Pin A4", "funcion": "Libre"},
    {"pin": "Pin A5", "funcion": "Libre"},
    {"pin": "Pin 0 (RX)", "funcion": "Libre"},
    {"pin": "Pin 1 (TX)", "funcion": "Libre"},
    {"pin": "Pin 2 (SDA / INT1)", "funcion": "Botón 1"},
    {"pin": "Pin 3 (SCL / INT0)", "funcion": "Botón 2"},
    {"pin": "Pin 4", "funcion": "Botón 3"},
    {"pin": "Pin 5 (PWM)", "funcion": "Botón 4"},
    {"pin": "Pin 6 (PWM)", "funcion": "Botón 5"},
    {"pin": "Pin 7 (INT4)", "funcion": "Botón 6"},
    {"pin": "Pin 8", "funcion": "Tira LED WS2812 #1"},
    {"pin": "Pin 9 (PWM)", "funcion": "Botón 7"},
    {"pin": "Pin 10 (PWM)", "funcion": "Botón 8"},
    {"pin": "Pin 11 (PWM)", "funcion": "Botón 9"},
    {"pin": "Pin 12", "funcion": "Botón 10"},
    {"pin": "Pin 13 (LED)", "funcion": "Botón 11"},
    {"pin": "Pin 14 (MISO ICSP)", "funcion": "Libre"},
    {"pin": "Pin 15 (SCK ICSP)", "funcion": "Libre"},
    {"pin": "Pin 16 (MOSI ICSP)", "funcion": "Libre"},
]

PINES_PRO_MICRO = [
    {"pin": "Pin A0 (PF7)", "funcion": "Eje 1 (A0)"},
    {"pin": "Pin A1 (PF6)", "funcion": "Eje 2 (A1)"},
    {"pin": "Pin A2 (PF5)", "funcion": "Eje 3 (A2)"},
    {"pin": "Pin A3 (PF4)", "funcion": "Eje 4 (A3)"},
    {"pin": "Pin 0 (RX)", "funcion": "Libre"},
    {"pin": "Pin 1 (TX)", "funcion": "Libre"},
    {"pin": "Pin 2 (SDA)", "funcion": "Botón 1"},
    {"pin": "Pin 3 (SCL)", "funcion": "Botón 2"},
    {"pin": "Pin 4 (A6)", "funcion": "Botón 3"},
    {"pin": "Pin 5 (PWM)", "funcion": "Botón 4"},
    {"pin": "Pin 6 (A7 / PWM)", "funcion": "Botón 5"},
    {"pin": "Pin 7 (INT4)", "funcion": "Botón 6"},
    {"pin": "Pin 8 (A8)", "funcion": "Tira LED WS2812 #1"},
    {"pin": "Pin 9 (A9 / PWM)", "funcion": "Botón 7"},
    {"pin": "Pin 10 (A10 / PWM)", "funcion": "Botón 8"},
    {"pin": "Pin 14 (MISO)", "funcion": "Botón 9"},
    {"pin": "Pin 15 (SCK)", "funcion": "Botón 10"},
    {"pin": "Pin 16 (MOSI)", "funcion": "Botón 11"},
]

PINES_ESP32_S3_SUPERMINI = [
    {"pin": "Pin 1", "funcion": "Libre"},
    {"pin": "Pin 2", "funcion": "Libre"},
    {"pin": "Pin 3", "funcion": "Libre"},
    {"pin": "Pin 4", "funcion": "Libre"},
    {"pin": "Pin 5", "funcion": "Libre"},
    {"pin": "Pin 6", "funcion": "Libre"},
    {"pin": "Pin 7 (TFT BLK)", "funcion": "TFT 1 - BLK (LED)"},
    {"pin": "Pin 8 (TFT RST)", "funcion": "TFT 1 - RST"},
    {"pin": "Pin 9 (TFT DC)", "funcion": "TFT 1 - DC"},
    {"pin": "Pin 10 (TFT CS)", "funcion": "TFT 1 - CS"},
    {"pin": "Pin 11 (TFT MOSI)", "funcion": "TFT 1 - MOSI (SDA)"},
    {"pin": "Pin 12 (TFT SCK)", "funcion": "TFT 1 - SCK (SCL)"},
    {"pin": "Pin 13", "funcion": "Libre"},
    {"pin": "Pin 33", "funcion": "Libre"},
    {"pin": "Pin 34", "funcion": "Libre"},
    {"pin": "Pin 35", "funcion": "Libre"},
    {"pin": "Pin 36", "funcion": "Libre"},
    {"pin": "Pin 37", "funcion": "Libre"},
    {"pin": "Pin 38", "funcion": "Libre"},
    {"pin": "Pin 39", "funcion": "Libre"},
    {"pin": "Pin 40", "funcion": "Libre"},
    {"pin": "Pin 41", "funcion": "Libre"},
    {"pin": "Pin 42", "funcion": "Libre"},
    {"pin": "Pin 43 (UART TX)", "funcion": "Libre"},
    {"pin": "Pin 44 (UART RX)", "funcion": "Libre"},
    {"pin": "Pin 45 (Strap)", "funcion": "Libre"},
    {"pin": "Pin 46 (Strap)", "funcion": "Libre"},
    {"pin": "Pin 47", "funcion": "Libre"},
    {"pin": "Pin 48 (RGB LED)", "funcion": "Libre"},
]

FUNCIONES_DISPONIBLES = (
    ["Libre"]
    + [f"Botón {i}" for i in range(1, 31)]
    + [f"Tira LED WS2812 #{i}" for i in range(1, 5)]
    + [f"Servo {i} (S{i})" for i in range(1, 5)]
    + [
        "Ventilador 1 HW-095 (M1 - ENA/PWM)",
        "Ventilador 1 HW-095 (M1 - IN1)",
        "Ventilador 1 HW-095 (M1 - IN2)",
        "Ventilador 2 HW-095 (M2 - ENA/PWM)",
        "Ventilador 2 HW-095 (M2 - IN1)",
        "Ventilador 2 HW-095 (M2 - IN2)",
        "Ventilador 3 HW-095 (M3 - ENA/PWM)",
        "Ventilador 3 HW-095 (M3 - IN1)",
        "Ventilador 3 HW-095 (M3 - IN2)",
        "Ventilador 4 HW-095 (M4 - ENA/PWM)",
        "Ventilador 4 HW-095 (M4 - IN1)",
        "Ventilador 4 HW-095 (M4 - IN2)",
    ]
    + [
        "TFT 1 - SCK (SCL)",
        "TFT 1 - MOSI (SDA)",
        "TFT 1 - CS",
        "TFT 1 - DC",
        "TFT 1 - RST",
        "TFT 1 - BLK (LED)",
        "TFT 2 - SCK (SCL)",
        "TFT 2 - MOSI (SDA)",
        "TFT 2 - CS",
        "TFT 2 - DC",
        "TFT 2 - RST",
        "TFT 2 - BLK (LED)",
    ]
    + [
        "Eje 1 (A0)",
        "Eje 2 (A1)",
        "Eje 3 (A2)",
        "Eje 4 (A3)",
        "Eje 5 (A4)",
        "Eje 6 (A5)",
        "Matriz Fila 0 (SW1, SW2, SW3)",
        "Matriz Fila 1 (SW4, SW5, SW6)",
        "Matriz Columna 0 (SW1, SW4)",
        "Matriz Columna 1 (SW2, SW5)",
        "Matriz Columna 2 (SW3, SW6)",
        "LED Indicador",
    ]
)


class _ActiveByFuncProxy:
    """Compatibilidad con vistas y generadores: un pin está activo si no es 'Libre'."""

    def __init__(self, dropdown):
        self._dd = dropdown

    def get(self) -> bool:
        return self._dd.get() != "Libre"

    def set(self, val: bool):
        if not val:
            self._dd.set("Libre")


class ScrollableDropdown(ctk.CTkFrame):
    """Desplegable oscuro con lista desplazable con la rueda del ratón."""

    _active_popup = None

    def __init__(self, parent, values: list[str], width: int = 340, command=None):
        super().__init__(parent, fg_color="transparent")
        self._values = list(values)
        self._value = "Libre"
        self._command = command
        self._width = width
        self._popup: tk.Toplevel | None = None

        self.btn = ctk.CTkButton(
            self,
            text="Libre  ▾",
            width=width,
            height=30,
            anchor="w",
            corner_radius=6,
            border_width=1,
            font=ctk.CTkFont(size=12),
            command=self._toggle_popup,
        )
        self.btn.pack(fill="x")
        self._refresh_style()

    def get(self) -> str:
        return self._value

    def set(self, val: str):
        self._value = str(val or "Libre")
        self._refresh_style()

    def _refresh_style(self):
        activo = self._value != "Libre"
        self.btn.configure(
            text=f"{self._value}  ▾",
            fg_color=PALETTE["bg_card"] if activo else PALETTE["bg_root"],
            hover_color=PALETTE["accent"],
            border_color=PALETTE["accent"] if activo else PALETTE["border"],
            text_color=PALETTE["text_primary"] if activo else PALETTE["text_muted"],
        )

    @classmethod
    def _close_any_popup(cls):
        if cls._active_popup is not None:
            try:
                cls._active_popup.destroy()
            except Exception:
                pass
            cls._active_popup = None

    def _close_popup(self):
        if self._popup is not None:
            try:
                self._popup.destroy()
            except Exception:
                pass
            if ScrollableDropdown._active_popup is self._popup:
                ScrollableDropdown._active_popup = None
            self._popup = None

    def _toggle_popup(self):
        if self._popup is not None and self._popup.winfo_exists():
            self._close_popup()
            return
        ScrollableDropdown._close_any_popup()

        pop = tk.Toplevel(self)
        pop.overrideredirect(True)
        pop.attributes("-topmost", True)
        pop.configure(bg=PALETTE["accent"])
        self._popup = pop
        ScrollableDropdown._active_popup = pop

        inner = tk.Frame(pop, bg=PALETTE["bg_card_alt"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        sb = ttk.Scrollbar(inner, orient="vertical")
        sb.pack(side="right", fill="y")

        lb = tk.Listbox(
            inner,
            height=12,
            bg=PALETTE["bg_card_alt"],
            fg=PALETTE["text_primary"],
            selectbackground=PALETTE["accent"],
            selectforeground="white",
            activestyle="none",
            borderwidth=0,
            highlightthickness=0,
            exportselection=False,
            font=("Segoe UI", 10),
            yscrollcommand=sb.set,
        )
        lb.pack(side="left", fill="both", expand=True)
        sb.configure(command=lb.yview)

        for item in self._values:
            lb.insert(tk.END, item)
        if self._value in self._values:
            idx = self._values.index(self._value)
            lb.selection_set(idx)
            lb.see(max(0, idx - 3))

        # Posición bajo el botón (o encima si no cabe abajo)
        self.update_idletasks()
        w = max(self._width, self.btn.winfo_width())
        h = 246
        x = self.btn.winfo_rootx()
        y_below = self.btn.winfo_rooty() + self.btn.winfo_height() + 2
        scr_h = self.winfo_screenheight()
        y = y_below if (y_below + h) <= scr_h - 30 else max(10, self.btn.winfo_rooty() - h - 2)
        pop.geometry(f"{w}x{h}+{x}+{y}")

        def _on_wheel(evt):
            delta = getattr(evt, "delta", 0)
            if delta:
                step = -3 if delta > 0 else 3
            else:
                step = -3 if getattr(evt, "num", 0) == 4 else 3
            lb.yview_scroll(step, "units")
            return "break"

        def _pick(_evt=None):
            sel = lb.curselection()
            if sel:
                chosen = lb.get(sel[0])
                self.set(chosen)
                self._close_popup()
                if self._command:
                    self._command(chosen)

        def _on_focus_out(_evt=None):
            def _check():
                if self._popup is None or not self._popup.winfo_exists():
                    return
                f = self.focus_get()
                if f is None or not str(f).startswith(str(self._popup)):
                    self._close_popup()
            self.after(80, _check)

        lb.bind("<MouseWheel>", _on_wheel)
        pop.bind("<MouseWheel>", _on_wheel)
        lb.bind("<Button-4>", _on_wheel)
        lb.bind("<Button-5>", _on_wheel)
        lb.bind("<ButtonRelease-1>", _pick)
        lb.bind("<Return>", _pick)
        lb.bind("<Escape>", lambda _e: self._close_popup())
        pop.bind("<Escape>", lambda _e: self._close_popup())
        pop.bind("<FocusOut>", _on_focus_out)
        lb.focus_set()


class CircuitDesignView(ctk.CTkFrame):
    """Diseñador interactivo del mapa de pines para Button Box."""

    def __init__(self, parent, on_change_cb):
        super().__init__(parent, fg_color="transparent")
        self.on_change_cb = on_change_cb
        self.elementos_circuito_ui: list[tuple] = []
        self._row_frames: list[ctk.CTkFrame] = []
        self.carpeta_circuitos = os.path.join(get_data_dir(), "firmware_buttonbox", "perfiles_circuitos")
        os.makedirs(self.carpeta_circuitos, exist_ok=True)
        self._build_ui()

    def _build_ui(self):
        top_card = make_card(self)
        top_card.pack(fill="x", padx=6, pady=(0, 8))

        bar = ctk.CTkFrame(top_card, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=10)
        ctk.CTkLabel(bar, text="Placa:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(0, 4))
        self.placa_var = tk.StringVar(value="Leonardo / Pro Micro")
        self.combo_placa = ctk.CTkComboBox(
            bar,
            variable=self.placa_var,
            values=["Leonardo / Pro Micro", "Arduino Pro Micro", "ESP32-S3 SuperMini"],
            width=185,
            state="readonly",
            command=self._on_board_change,
        )
        self.combo_placa.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(bar, text="Perfil de Circuito:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(0, 8))

        presets = self.escanear_circuitos_existentes()
        self.combo_circuito = ctk.CTkComboBox(bar, values=presets, width=230)
        self.combo_circuito.pack(side="left", padx=4)
        self.combo_circuito.set("Preset Fábrica (Base)")

        ctk.CTkButton(
            bar,
            text="📂 Cargar Circuito",
            fg_color=PALETTE["accent"],
            width=125,
            command=lambda: self.cargar_circuito_json(self.combo_circuito.get()),
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            bar,
            text="🧹 Deseleccionar Todo",
            fg_color=PALETTE["bg_card_alt"],
            hover_color=PALETTE["danger"],
            width=155,
            command=self.deseleccionar_todo,
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            bar,
            text="💾 Guardar Circuito",
            fg_color=PALETTE["success"],
            hover_color=PALETTE["success_hover"],
            width=145,
            command=self.guardar_circuito_json,
        ).pack(side="right")

        info = make_card(self)
        info.pack(fill="x", padx=6, pady=(0, 8))
        ctk.CTkLabel(
            info,
            text="⚡ CONFIGURACIÓN FÍSICA — BOTONES (1–30), TIRAS WS2812 (1–4), SERVOS (1–4), VENTILADORES HW-095 (M1–M4), TFT (1–2), EJES Y MATRIZ 2x3",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=PALETTE["accent"],
        ).pack(anchor="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(
            info,
            text="• Elige tu Placa (Leonardo, Pro Micro o ESP32-S3 SuperMini) y haz clic en cualquier pin para asignarle Botón 1..30, Tiras WS2812, Servos, Ventiladores HW-095 (ENA/IN1/IN2) o TFT.",
            font=ctk.CTkFont(size=12),
            text_color=PALETTE["text_secondary"],
        ).pack(anchor="w", padx=14, pady=(0, 10))

        scroll_card = make_card(self)
        scroll_card.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        self.scroll_pines = ctk.CTkScrollableFrame(scroll_card, fg_color="transparent", label_text="Asignación y Mapeo de Pines Físicos")
        self.scroll_pines.pack(fill="both", expand=True, padx=8, pady=8)

        hdr = ctk.CTkFrame(self.scroll_pines, fg_color="transparent")
        hdr.pack(fill="x", pady=4)
        self.lbl_pin_hdr = ctk.CTkLabel(hdr, text="Pin Físico (Leonardo / Pro Micro)", font=ctk.CTkFont(weight="bold"), width=230, anchor="w")
        self.lbl_pin_hdr.pack(side="left", padx=16)
        ctk.CTkLabel(hdr, text="Función Asignada (clic + rueda del ratón)", font=ctk.CTkFont(weight="bold"), width=350, anchor="w").pack(side="left", padx=10)

        self._rebuild_pin_rows("Leonardo / Pro Micro")

    def _on_board_change(self, board_name: str):
        self._rebuild_pin_rows(board_name)
        self._notify()

    def _rebuild_pin_rows(self, board_name: str):
        for rf in self._row_frames:
            rf.destroy()
        self._row_frames.clear()
        self.elementos_circuito_ui.clear()

        self.lbl_pin_hdr.configure(text=f"Pin Físico ({board_name})")
        if "ESP32" in board_name:
            pins_src = PINES_ESP32_S3_SUPERMINI
        elif board_name == "Arduino Pro Micro":
            pins_src = PINES_PRO_MICRO
        else:
            pins_src = PINES_HARDWARE_BASE

        for item in pins_src:
            row = ctk.CTkFrame(self.scroll_pines, fg_color=PALETTE["bg_card_alt"], corner_radius=6)
            row.pack(fill="x", pady=3, padx=4)
            self._row_frames.append(row)

            ctk.CTkLabel(row, text=item["pin"], font=ctk.CTkFont(size=12, weight="bold"), width=230, anchor="w").pack(side="left", padx=16, pady=6)

            dd_func = ScrollableDropdown(row, values=FUNCIONES_DISPONIBLES, width=350, command=lambda _v: self._notify())
            dd_func.set(item["funcion"])
            dd_func.pack(side="left", padx=10, pady=4)

            chk_proxy = _ActiveByFuncProxy(dd_func)
            self.elementos_circuito_ui.append((item["pin"], chk_proxy, dd_func))

    def _notify(self):
        if self.on_change_cb:
            self.on_change_cb(self.combo_circuito.get())

    def deseleccionar_todo(self):
        for _, _, dd in self.elementos_circuito_ui:
            dd.set("Libre")
        self._notify()

    def escanear_circuitos_existentes(self) -> list[str]:
        presets = ["Preset Fábrica (Base)"]
        try:
            if os.path.exists(self.carpeta_circuitos):
                for archivo in sorted(os.listdir(self.carpeta_circuitos)):
                    if archivo.startswith("circuito_") and archivo.endswith(".json"):
                        limpio = archivo.replace("circuito_", "").replace(".json", "")
                        if limpio not in presets:
                            presets.append(limpio)
        except Exception:
            pass
        return presets

    def guardar_circuito_json(self):
        nombre = self.combo_circuito.get().strip()
        if not nombre or nombre == "Preset Fábrica (Base)":
            nombre = "Mi_ButtonBox"
        datos = [
            {"pin": pin_n, "activo": (dd.get() != "Libre"), "funcion": dd.get()}
            for pin_n, _, dd in self.elementos_circuito_ui
        ]
        filename = os.path.join(self.carpeta_circuitos, f"circuito_{nombre}.json")
        try:
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(datos, f, indent=4, ensure_ascii=False)
            nuevos = self.escanear_circuitos_existentes()
            self.combo_circuito.configure(values=nuevos)
            self.combo_circuito.set(nombre)
            self._notify()
            messagebox.showinfo("Circuito Guardado", f"Circuito '{nombre}' guardado.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar el circuito: {e}")

    def cargar_circuito_json(self, nombre: str):
        if nombre == "Preset Fábrica (Base)":
            self.placa_var.set("Leonardo / Pro Micro")
            self._rebuild_pin_rows("Leonardo / Pro Micro")
            self._notify()
            return

        filename = os.path.join(self.carpeta_circuitos, f"circuito_{nombre}.json")
        if not os.path.isfile(filename):
            return
        try:
            with open(filename, "r", encoding="utf-8") as f:
                datos_cargados = json.load(f)

            is_esp32 = "ESP32" in nombre.upper()
            if not is_esp32:
                for item_g in datos_cargados:
                    m_num = re.search(r"Pin\s+(\d+)", item_g.get("pin", ""))
                    if m_num and int(m_num.group(1)) >= 33:
                        is_esp32 = True
                        break
            if is_esp32:
                target_board = "ESP32-S3 SuperMini"
            elif "PRO MICRO" in nombre.upper() or "PROMICRO" in nombre.upper():
                target_board = "Arduino Pro Micro"
            else:
                target_board = "Leonardo / Pro Micro"
            self.placa_var.set(target_board)
            self._rebuild_pin_rows(target_board)

            for _, _, dd in self.elementos_circuito_ui:
                dd.set("Libre")

            for item_g in datos_cargados:
                pin_g = item_g.get("pin", "")
                m = re.search(r"Pin\s+([A-Za-z0-9]+)", pin_g)
                clave = m.group(1) if m else pin_g
                for pin_n, _, dd in self.elementos_circuito_ui:
                    m_ui = re.search(r"Pin\s+([A-Za-z0-9]+)", pin_n)
                    clave_ui = m_ui.group(1) if m_ui else pin_n
                    if clave.upper() == clave_ui.upper():
                        func_g = item_g.get("funcion", "Libre") if item_g.get("activo", True) else "Libre"
                        dd.set(func_g or "Libre")
                        break
            self._notify()
        except Exception as e:
            messagebox.showerror("Error", f"Error cargando circuito: {e}")


class PinoutView(ctk.CTkFrame):
    """Guía visual de soldadura y cableado para Button Box y Telemetría."""

    def __init__(self, parent, circuit_view: CircuitDesignView):
        super().__init__(parent, fg_color="transparent")
        self.circuit_view = circuit_view
        self.img_pinout = None
        self._orig_pinout_img: Image.Image | None = None
        self._zoom_factor = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._drag_last: tuple[int, int] | None = None
        self._photo_ref = None
        self._build_ui()
        self.actualizar_texto_pinout_dinamico()

    def _build_ui(self):
        hdr = make_card(self)
        hdr.pack(fill="x", padx=6, pady=(0, 8))
        ctk.CTkLabel(
            hdr,
            text="🔌 GUÍA DE CONEXIÓN Y SOLDADURA (BUTTON BOX & TELEMETRÍA SP2)",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(pady=10)

        cols = ctk.CTkFrame(self, fg_color="transparent")
        cols.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        left = make_card(cols)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))

        self.seg_placa = ctk.CTkSegmentedButton(
            left,
            values=[
                "Arduino Leonardo R3",
                "Arduino Pro Micro",
                "ESP32-S3 DevKitC-1",
                "ESP32-S3 SuperMini",
            ],
            command=self.cambiar_vista_placa,
        )
        self.seg_placa.pack(fill="x", padx=14, pady=(12, 6))
        self.seg_placa.set("Arduino Leonardo R3")

        zoom_bar = ctk.CTkFrame(left, fg_color="transparent")
        zoom_bar.pack(fill="x", padx=14, pady=(0, 6))
        ctk.CTkButton(zoom_bar, text="➖", width=34, height=26, fg_color=PALETTE["bg_card_alt"], command=lambda: self._cambiar_zoom(0.8)).pack(side="left", padx=(0, 4))
        ctk.CTkButton(zoom_bar, text="Ajustar", width=68, height=26, fg_color=PALETTE["bg_card_alt"], command=self._ajustar_zoom_canvas).pack(side="left", padx=(0, 4))
        ctk.CTkButton(zoom_bar, text="➕", width=34, height=26, fg_color=PALETTE["bg_card_alt"], command=lambda: self._cambiar_zoom(1.25)).pack(side="left", padx=(0, 8))
        self.lbl_zoom = ctk.CTkLabel(zoom_bar, text="100%", font=ctk.CTkFont(size=11, family="Consolas"), text_color=PALETTE["text_secondary"])
        self.lbl_zoom.pack(side="left")
        ctk.CTkButton(zoom_bar, text="🔍 Ampliar", width=92, height=26, fg_color=PALETTE["accent"], command=self._abrir_visor_ampliado).pack(side="right")
        ctk.CTkLabel(zoom_bar, text="Rueda = zoom · Arrastrar = mover", font=ctk.CTkFont(size=10), text_color=PALETTE["text_muted"]).pack(side="right", padx=(0, 10))

        self.canvas_pinout = tk.Canvas(left, bg="#111827", highlightthickness=1, highlightbackground="#334155", cursor="fleur")
        self.canvas_pinout.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.canvas_pinout.bind("<Configure>", lambda _e: self._on_canvas_configure())
        self.canvas_pinout.bind("<MouseWheel>", self._on_mouse_wheel)
        self.canvas_pinout.bind("<ButtonPress-1>", self._on_drag_start)
        self.canvas_pinout.bind("<B1-Motion>", self._on_drag_move)
        self.canvas_pinout.bind("<ButtonRelease-1>", lambda _e: setattr(self, "_drag_last", None))
        self.canvas_pinout.bind("<Double-Button-1>", lambda _e: self._ajustar_zoom_canvas())

        right = make_card(cols)
        right.pack(side="right", fill="both", expand=True)

        self.lbl_right_title = ctk.CTkLabel(
            right,
            text="📌 PINES ACTIVOS A SOLDAR (SEGÚN TU CIRCUITO)",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=PALETTE["success"],
        )
        self.lbl_right_title.pack(pady=(12, 6))

        scroll_txt = ctk.CTkScrollableFrame(right, fg_color="transparent")
        scroll_txt.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self.lbl_guia = ctk.CTkLabel(
            scroll_txt,
            text="",
            font=ctk.CTkFont(size=12, family="Consolas"),
            justify="left",
            anchor="nw",
        )
        self.lbl_guia.pack(fill="both", expand=True)

        self.cambiar_vista_placa("Arduino Leonardo R3")

    def _on_canvas_configure(self):
        if self._orig_pinout_img is not None:
            if self._pan_x == 0.0 and self._pan_y == 0.0:
                self._ajustar_zoom_canvas()
            else:
                self._render_pinout_canvas()

    def _ajustar_zoom_canvas(self):
        if self._orig_pinout_img is None:
            return
        cw = max(120, self.canvas_pinout.winfo_width() - 16)
        ch = max(120, self.canvas_pinout.winfo_height() - 16)
        iw, ih = self._orig_pinout_img.size
        self._zoom_factor = max(0.15, min(3.0, min(cw / iw, ch / ih)))
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._render_pinout_canvas()

    def _cambiar_zoom(self, mult: float):
        if self._orig_pinout_img is None:
            return
        self._zoom_factor = max(0.20, min(4.5, self._zoom_factor * mult))
        self._render_pinout_canvas()

    def _on_mouse_wheel(self, event):
        if event.delta > 0:
            self._cambiar_zoom(1.15)
        elif event.delta < 0:
            self._cambiar_zoom(1.0 / 1.15)

    def _on_drag_start(self, event):
        self._drag_last = (event.x, event.y)

    def _on_drag_move(self, event):
        if self._drag_last is None or self._orig_pinout_img is None:
            return
        dx = event.x - self._drag_last[0]
        dy = event.y - self._drag_last[1]
        self._drag_last = (event.x, event.y)
        self._pan_x += dx
        self._pan_y += dy
        self._render_pinout_canvas()

    def _render_pinout_canvas(self):
        self.canvas_pinout.delete("all")
        if self._orig_pinout_img is None:
            return
        cw = max(100, self.canvas_pinout.winfo_width())
        ch = max(100, self.canvas_pinout.winfo_height())
        iw, ih = self._orig_pinout_img.size
        nw = max(24, int(round(iw * self._zoom_factor)))
        nh = max(24, int(round(ih * self._zoom_factor)))
        resized = self._orig_pinout_img.resize((nw, nh), Image.Resampling.LANCZOS)
        self._photo_ref = ImageTk.PhotoImage(resized)
        cx = (cw / 2.0) + self._pan_x
        cy = (ch / 2.0) + self._pan_y
        self.canvas_pinout.create_image(cx, cy, image=self._photo_ref, anchor="center")
        self.lbl_zoom.configure(text=f"{int(round(self._zoom_factor * 100))}%")

    def _abrir_visor_ampliado(self):
        if self._orig_pinout_img is None:
            return
        win = ctk.CTkToplevel(self)
        win.title(f"Pinout — {self.seg_placa.get()}")
        win.geometry("1120x780")
        try:
            win.after(60, win.focus_force)
        except Exception:
            pass

        state = {"img": self._orig_pinout_img, "zoom": 1.0, "px": 0.0, "py": 0.0, "drag": None, "photo": None}

        top = ctk.CTkFrame(win, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=8)
        lbl_z = ctk.CTkLabel(top, text="100%", font=ctk.CTkFont(size=12, family="Consolas", weight="bold"))

        cv = tk.Canvas(win, bg="#0f172a", highlightthickness=0, cursor="fleur")
        cv.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        def _render():
            cv.delete("all")
            cw = max(120, cv.winfo_width())
            ch = max(120, cv.winfo_height())
            iw, ih = state["img"].size
            nw = max(32, int(round(iw * state["zoom"])))
            nh = max(32, int(round(ih * state["zoom"])))
            res = state["img"].resize((nw, nh), Image.Resampling.LANCZOS)
            state["photo"] = ImageTk.PhotoImage(res)
            cv.create_image((cw / 2.0) + state["px"], (ch / 2.0) + state["py"], image=state["photo"], anchor="center")
            lbl_z.configure(text=f"{int(round(state['zoom'] * 100))}%")

        def _fit():
            cw = max(120, cv.winfo_width() - 24)
            ch = max(120, cv.winfo_height() - 24)
            iw, ih = state["img"].size
            state["zoom"] = max(0.2, min(3.5, min(cw / iw, ch / ih)))
            state["px"] = 0.0
            state["py"] = 0.0
            _render()

        def _zoom(mult: float):
            state["zoom"] = max(0.2, min(5.0, state["zoom"] * mult))
            _render()

        ctk.CTkButton(top, text="➖ Alejar", width=88, command=lambda: _zoom(0.8)).pack(side="left", padx=(0, 6))
        ctk.CTkButton(top, text="Ajustar", width=78, command=_fit).pack(side="left", padx=(0, 6))
        ctk.CTkButton(top, text="➕ Acercar", width=92, command=lambda: _zoom(1.25)).pack(side="left", padx=(0, 10))
        lbl_z.pack(side="left")
        ctk.CTkLabel(top, text="Rueda del ratón: zoom · Arrastrar: mover · Doble clic: ajustar", text_color=PALETTE["text_secondary"]).pack(side="right")

        cv.bind("<Configure>", lambda _e: _fit() if state["px"] == 0.0 and state["py"] == 0.0 else _render())
        cv.bind("<MouseWheel>", lambda e: _zoom(1.15 if e.delta > 0 else (1.0 / 1.15)))
        cv.bind("<ButtonPress-1>", lambda e: state.__setitem__("drag", (e.x, e.y)))
        cv.bind("<ButtonRelease-1>", lambda _e: state.__setitem__("drag", None))
        cv.bind("<Double-Button-1>", lambda _e: _fit())

        def _drag_mv(e):
            if state["drag"] is None:
                return
            state["px"] += e.x - state["drag"][0]
            state["py"] += e.y - state["drag"][1]
            state["drag"] = (e.x, e.y)
            _render()

        cv.bind("<B1-Motion>", _drag_mv)
        win.after(80, _fit)

    def cambiar_vista_placa(self, seleccion: str):
        if "SuperMini" in seleccion:
            rel = os.path.join("sources", "graphics", "pinout_esp32_s3_supermini.jpg")
        elif "ESP32-S3" in seleccion or "ESP32" in seleccion:
            rel = os.path.join("sources", "graphics", "pinout_esp32_s3.jpg")
        elif "Leonardo" in seleccion:
            rel = os.path.join("sources", "graphics", "pinout_leonardo.jpg")
        else:
            rel = os.path.join("sources", "graphics", "pinout_pro_micro.jpg")

        ruta = get_resource_path(rel)
        if os.path.isfile(ruta):
            try:
                self._orig_pinout_img = Image.open(ruta).convert("RGB")
                self._pan_x = 0.0
                self._pan_y = 0.0
                self.after(20, self._ajustar_zoom_canvas)
            except Exception as e:
                self._orig_pinout_img = None
                self.canvas_pinout.delete("all")
                self.canvas_pinout.create_text(220, 180, text=f"Error cargando imagen:\n{e}", fill="#f87171")
        else:
            self._orig_pinout_img = None
            self.canvas_pinout.delete("all")
            self.canvas_pinout.create_text(220, 180, text=f"⚠️ Imagen no encontrada:\n{ruta}", fill="#fbbf24")
        self.actualizar_texto_pinout_dinamico()

    def actualizar_texto_pinout_dinamico(self):
        sel = self.seg_placa.get()
        if "ESP32" in sel:
            es_supermini = "SuperMini" in sel
            self.lbl_right_title.configure(
                text=f"📌 CABLEADO Y GUÍA DE SOLDADURA ({'ESP32-S3 SUPERMINI' if es_supermini else 'ESP32-S3 DEVKITC-1'})"
            )
            if es_supermini:
                tabla = (
                    "🟢 CONEXIONES TFT GC9A01A → ESP32-S3 SUPERMINI (FSPI):\n"
                    "  Lado DERECHO (arriba → abajo, USB-C arriba):\n"
                    "    • GND      → TFT GND (Negro)\n"
                    "    • 3V3      → TFT VCC 3.3V (Rojo — ¡NUNCA 5V!)\n"
                    "    • GPIO 12  → TFT SCL / SCK (Morado)\n"
                    "    • GPIO 11  → TFT SDA / MOSI (Cian)\n"
                    "    • GPIO 10  → TFT CS (Amarillo)\n"
                    "    • GPIO 9   → TFT DC (Naranja)\n"
                    "    • GPIO 8   → TFT RES / RST (Blanco)\n"
                    "  Lado IZQUIERDO:\n"
                    "    • GPIO 7   → TFT BLK / LED (Verde, o puentea BLK a 3V3)\n"
                    "    • GPIO 4   → Tira LED WS2812 DIN (+ 5V y GND)\n"
                    "    • GPIO 35..47 (parte trasera) → Botones hacia GND\n"
                )
            else:
                tabla = (
                    "🟢 CONEXIONES TFT GC9A01A (240x240) → ESP32-S3 DEVKITC-1 (FSPI):\n"
                    "  • VCC (Rojo)      → 3V3   (¡NUNCA 5V!)\n"
                    "  • GND (Negro)     → GND\n"
                    "  • SCL/SCK (Mor.)  → GPIO 12\n"
                    "  • SDA/MOSI (Cian) → GPIO 11\n"
                    "  • CS (Amarillo)   → GPIO 10\n"
                    "  • DC (Naranja)    → GPIO 9\n"
                    "  • RST/RES (Blanco)→ GPIO 8\n"
                    "  • BLK/LED (Verde) → GPIO 7 (o directo a 3V3)\n"
                    "  • WS2812 DIN      → GPIO 4 (+ 5V y GND)\n"
                    "  ⚠️ Evita GPIO 19/20 (USB nativo) y GPIO 0/45/46 (strapping).\n"
                )

            guia_soldadura = (
                "\n🔥 CÓMO SOLDARLO PASO A PASO (SIN DAÑAR LA PLACA):\n"
                "  1. Preparación: Desconecta el USB. Prepara soldador a 320–340 °C,\n"
                "     estaño fino (0.6–0.8 mm con flux), cable flexible 26–28 AWG\n"
                "     y funda termorretráctil de 2 mm.\n"
                "  2. Opción recomendada (desmontable): Suelda primero la tira de\n"
                "     pines macho en el ESP32 apoyándola en una protoboard para que\n"
                "     quede recta. Suelda primero 2 esquinas opuestas, comprueba\n"
                "     alineación y suelda el resto (1–2 s por pad).\n"
                "  3. Opción directa (compacta para cabina): Estaña primero cada\n"
                "     pad del ESP32 y la punta de cada cable (2 mm pelados). Mete\n"
                "     un trozo de termorretráctil en cada cable ANTES de soldar.\n"
                "  4. Orden de soldadura: Empieza por GND (Negro) y 3V3 (Rojo),\n"
                "     luego las 6 líneas SPI (SCK, MOSI, CS, DC, RST, BLK).\n"
                "     En la S3 SuperMini los pines 7–12 van seguidos: evita puentes\n"
                "     de estaño entre pads vecinos.\n"
                "  5. Revisión antes de enchufar USB: Comprueba con multímetro en\n"
                "     continuidad que NO haya corto entre 3V3 y GND ni entre pines\n"
                "     adyacentes. Limpia restos de flux con alcohol isopropílico.\n\n"
                "🕹️ CONTROLES EN PANTALLA (Botón BOOT / GPIO 0 integrado):\n"
                "  • 1 clic corto: Cambiar pantalla (Mapa → Horizonte PFD → Radar)\n"
                "  • Doble clic rápido: Cambiar Zoom (15 / 30 / 60 / 120 m/px)\n"
                "  • Mantener >0.6 s: Alternar Heading-Up / North-Up"
            )
            self.lbl_guia.configure(text=tabla + guia_soldadura)
            return

        self.lbl_right_title.configure(text="📌 PINES ACTIVOS A SOLDAR (SEGÚN TU CIRCUITO)")
        sliders, botones, tiras, servos, motores, tfts, encoders, matriz, otros = [], [], [], [], [], [], [], [], []
        for pin_n, chk, cb in self.circuit_view.elementos_circuito_ui:
            if chk.get():
                func = cb.get()
                if func == "Libre":
                    continue
                line = f"• {pin_n} ➔ {func}"
                if "Slider" in func or "Eje" in func:
                    sliders.append(line)
                elif "Tira LED WS2812" in func:
                    tiras.append(line)
                elif "Servo" in func:
                    servos.append(line)
                elif "Ventilador" in func or "HW-095" in func:
                    motores.append(line)
                elif "TFT" in func:
                    tfts.append(line)
                elif "Matriz" in func:
                    matriz.append(line)
                elif "Botón" in func or "Boton" in func:
                    botones.append(line)
                elif "Encoder" in func:
                    encoders.append(line)
                else:
                    otros.append(line)

        partes = []
        if sliders:
            partes.append("🟢 SLIDERS / EJES ANALÓGICOS:\n" + "\n".join(sliders))
        if tiras:
            partes.append("🟢 TIRAS LED WS2812 (5V + GND + DIN con R 330Ω):\n" + "\n".join(tiras))
        if servos:
            partes.append("🟢 SERVOS (Señal PWM + 5V + GND):\n" + "\n".join(servos))
        if motores:
            partes.append("🟢 VENTILADORES / MOTORES HW-095 L298N (Quita jumper ENA + 12V ext. + GND común):\n" + "\n".join(motores))
        if tfts:
            partes.append("🟢 PANTALLAS TFT GC9A01 (VCC 3.3V + GND + SPI):\n" + "\n".join(tfts))
        if matriz:
            partes.append("🟢 MATRIZ 2x3 DE PULSADORES:\n" + "\n".join(matriz))
        if botones:
            partes.append("🟢 BOTONES DIGITALES:\n" + "\n".join(botones))
        if encoders:
            partes.append("🟢 ENCODERS ROTATIVOS:\n" + "\n".join(encoders))
        if otros:
            partes.append("🟢 OTROS:\n" + "\n".join(otros))
        partes.append("⚡ ALIMENTACIÓN:\n• VCC (5V) ➔ Positivo común potenciómetros, servos y tiras LED (TFT a 3.3V)\n• GND      ➔ Masa común de todos los módulos")
        self.lbl_guia.configure(text="\n\n".join(partes))

"""Vistas en tiempo real de Calibración y Monitor de Pines del Button Box."""

import json
import os
import re
import threading
import time
from tkinter import messagebox
import customtkinter as ctk
import serial

from app.arduino_manager import extract_com_port, list_serial_ports_detailed
from app.paths import get_data_dir
from app.ui_theme import PALETTE, make_card


class CalibrationView(ctk.CTkFrame):
    """Calibración en tiempo real de Sliders/Ejes (con guardado EEPROM en placa), Botones y 6 Encoders."""

    def __init__(self, parent, app_ctrl):
        super().__init__(parent, fg_color="transparent")
        self.app_ctrl = app_ctrl
        self.arduino: serial.Serial | None = None
        self.connected_port = ""
        self._paused_tm_port = ""
        self.ejecutando = True
        self._serial_lock = threading.Lock()
        self._ultimos_enc_valores: dict[str, int] = {}

        self.carpeta_perfiles = os.path.join(get_data_dir(), "perfiles")
        os.makedirs(self.carpeta_perfiles, exist_ok=True)

        self.sliders_ui = []
        self.labels_valores = []
        self.entries_nombres = []
        self.axis_controls: list[dict] = []
        self.botones_ui = {}
        self.encoders_ui = {}
        self.sliders_detectados_orden: list[str] = []

        self._build_ui()
        self.refresh_ports()
        self.reconstruir_grid_calibracion()

        threading.Thread(target=self._bucle_recepcion_datos, daemon=True).start()

    def _build_ui(self):
        top = make_card(self)
        top.pack(fill="x", padx=6, pady=(0, 8))

        row = ctk.CTkFrame(top, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=10)

        ctk.CTkLabel(row, text="Puerto Button Box:").pack(side="left", padx=(0, 6))
        self.combo_com = ctk.CTkComboBox(row, values=[], width=200)
        self.combo_com.pack(side="left", padx=(0, 4))
        ctk.CTkButton(row, text="↻", width=34, fg_color=PALETTE["bg_card_alt"], command=self.refresh_ports).pack(side="left", padx=(0, 8))

        self.btn_conectar = ctk.CTkButton(row, text="Conectar", width=120, fg_color=PALETTE["accent"], command=self.gestionar_conexion)
        self.btn_conectar.pack(side="left", padx=4)

        ctk.CTkLabel(row, text="Perfil:").pack(side="left", padx=(18, 6))
        self.combo_perfiles = ctk.CTkComboBox(row, values=self.escanear_perfiles_existentes(), width=180)
        self.combo_perfiles.pack(side="left", padx=4)
        self.combo_perfiles.set("Predeterminado")

        ctk.CTkButton(row, text="📂 Cargar", width=85, fg_color=PALETTE["bg_card_alt"], command=lambda: self.cargar_perfil_json(self.combo_perfiles.get())).pack(side="left", padx=4)
        ctk.CTkButton(row, text="💾 Perfil", width=85, fg_color=PALETTE["bg_card_alt"], command=self.guardar_perfil_json).pack(side="left", padx=4)

        grid_card = make_card(self)
        grid_card.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        self.grid_container = ctk.CTkScrollableFrame(
            grid_card,
            fg_color="transparent",
            label_text="Componentes Detectados (Calibración Hardware EEPROM de Ejes, Botones y 6 Encoders)",
        )
        self.grid_container.pack(fill="both", expand=True, padx=8, pady=8)

        bar = ctk.CTkFrame(grid_card, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(0, 10))
        self.label_status_calib = ctk.CTkLabel(
            bar,
            text="Estado: Desconectado.",
            text_color=PALETTE["warning"],
            font=ctk.CTkFont(weight="bold"),
        )
        self.label_status_calib.pack(side="left", fill="x", expand=True, anchor="w")

        ctk.CTkButton(
            bar,
            text="📥 Leer de Placa",
            width=125,
            fg_color=PALETTE["bg_card_alt"],
            command=self.leer_calibracion_placa,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bar,
            text="↺ Reset Placa",
            width=110,
            fg_color=PALETTE["bg_card_alt"],
            command=self.resetear_calibracion_placa,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bar,
            text="💾 Guardar en Placa (EEPROM)",
            width=210,
            fg_color=PALETTE["success"],
            hover_color=PALETTE["success_hover"],
            font=ctk.CTkFont(weight="bold"),
            command=self.guardar_calibracion_en_placa,
        ).pack(side="right", padx=(6, 0))

    def refresh_ports(self):
        ports = list_serial_ports_detailed()
        labels = [p["label"] for p in ports]
        self.combo_com.configure(values=labels or ["COM12"])
        if labels:
            cur = extract_com_port(self.combo_com.get())
            match = next((p["label"] for p in ports if p["device"] == cur), None)
            self.combo_com.set(match or labels[0])
        elif not self.combo_com.get():
            self.combo_com.set("COM12")

    def reconstruir_grid_calibracion(self):
        for w in self.grid_container.winfo_children():
            w.destroy()

        self.sliders_ui.clear()
        self.labels_valores.clear()
        self.entries_nombres.clear()
        self.axis_controls.clear()
        self.botones_ui.clear()
        self.encoders_ui.clear()

        sliders_det, botones_det, encoders_det = [], [], []
        elementos = self.app_ctrl.get_circuit_elements()
        if elementos:
            tiene_matriz = any("Matriz" in cb.get() for _, chk, cb in elementos if chk.get())
            for _, chk, cb in elementos:
                if not chk.get():
                    continue
                func = cb.get()
                if "Slider" in func or "Eje" in func:
                    sliders_det.append(func)
                elif "Botón" in func or "Boton" in func:
                    botones_det.append(func)
                elif "Encoder" in func:
                    base = func.split(")")[0] + ")" if ")" in func else " ".join(func.split()[:2])
                    if base not in encoders_det:
                        encoders_det.append(base)
            if tiene_matriz:
                for k in range(1, 7):
                    b_n = f"Pulsador SW {k} (Enc {k})"
                    if b_n not in botones_det:
                        botones_det.append(b_n)
                    e_n = f"Encoder {k}"
                    if e_n not in encoders_det:
                        encoders_det.append(e_n)

        def _clave_nat(txt: str):
            return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", txt)]

        sliders_det.sort(key=_clave_nat)
        botones_det.sort(key=_clave_nat)
        self.sliders_detectados_orden = list(sliders_det)

        if sliders_det:
            ctk.CTkLabel(
                self.grid_container,
                text="🎚️ Sliders y Ejes Analógicos (Calibración de Recorrido → Windows HID / EEPROM)",
                font=ctk.CTkFont(size=14, weight="bold"),
                text_color=PALETTE["accent"],
            ).pack(anchor="w", padx=10, pady=(8, 2))
            ctk.CTkLabel(
                self.grid_container,
                text="Ajusta Mín/Máx (o indica grados Pot° → Útil°, p.ej. 200° → 90°) y pulsa 'Guardar en Placa (EEPROM)' para que Windows detecte el 0–100% real.",
                font=ctk.CTkFont(size=11),
                text_color=PALETTE["text_secondary"],
            ).pack(anchor="w", padx=10, pady=(0, 6))

            for idx, nom in enumerate(sliders_det):
                card = ctk.CTkFrame(self.grid_container, fg_color=PALETTE["bg_card_alt"], corner_radius=8)
                card.pack(fill="x", pady=4, padx=6)

                # Fila 1: Nombre, barra calibrada y lectura en vivo
                row1 = ctk.CTkFrame(card, fg_color="transparent")
                row1.pack(fill="x", padx=10, pady=(8, 4))

                entry_nom = ctk.CTkEntry(row1, width=170, font=ctk.CTkFont(size=12, weight="bold"))
                entry_nom.insert(0, nom)
                entry_nom.pack(side="left", padx=(0, 10))
                self.entries_nombres.append(entry_nom)

                bar = ctk.CTkProgressBar(row1, width=250)
                bar.pack(side="left", padx=8, fill="x", expand=True)
                bar.set(0.0)
                self.sliders_ui.append(bar)

                lbl_v = ctk.CTkLabel(
                    row1,
                    text="Win: 0% (0) | ADC: 0",
                    font=ctk.CTkFont(size=12, family="Consolas"),
                    width=205,
                    anchor="e",
                )
                lbl_v.pack(side="right", padx=(8, 0))
                self.labels_valores.append(lbl_v)

                # Fila 2: Controles de calibración de recorrido
                row2 = ctk.CTkFrame(card, fg_color="transparent")
                row2.pack(fill="x", padx=10, pady=(2, 8))

                ctk.CTkLabel(row2, text="Mín:", font=ctk.CTkFont(size=11)).pack(side="left", padx=(0, 3))
                entry_min = ctk.CTkEntry(row2, width=54, font=ctk.CTkFont(size=11, family="Consolas"))
                entry_min.insert(0, "0")
                entry_min.pack(side="left", padx=(0, 3))
                ctk.CTkButton(
                    row2,
                    text="📍Mín",
                    width=52,
                    height=26,
                    fg_color=PALETTE["accent"],
                    command=lambda i=idx: self.fijar_min_eje(i),
                ).pack(side="left", padx=(0, 8))

                ctk.CTkLabel(row2, text="Máx:", font=ctk.CTkFont(size=11)).pack(side="left", padx=(0, 3))
                entry_max = ctk.CTkEntry(row2, width=54, font=ctk.CTkFont(size=11, family="Consolas"))
                entry_max.insert(0, "1023")
                entry_max.pack(side="left", padx=(0, 3))
                ctk.CTkButton(
                    row2,
                    text="📍Máx",
                    width=52,
                    height=26,
                    fg_color=PALETTE["accent"],
                    command=lambda i=idx: self.fijar_max_eje(i),
                ).pack(side="left", padx=(0, 8))

                btn_auto = ctk.CTkButton(
                    row2,
                    text="🎯 Auto-Rango",
                    width=98,
                    height=26,
                    fg_color="#334155",
                    hover_color="#475569",
                    command=lambda i=idx: self.alternar_auto_rango(i),
                )
                btn_auto.pack(side="left", padx=(0, 10))

                ctk.CTkLabel(row2, text="Pot°:", font=ctk.CTkFont(size=11), text_color=PALETTE["text_secondary"]).pack(side="left", padx=(0, 2))
                entry_deg_total = ctk.CTkEntry(row2, width=44, font=ctk.CTkFont(size=11, family="Consolas"))
                entry_deg_total.insert(0, "200")
                entry_deg_total.pack(side="left", padx=(0, 4))

                ctk.CTkLabel(row2, text="→ Útil°:", font=ctk.CTkFont(size=11), text_color=PALETTE["text_secondary"]).pack(side="left", padx=(0, 2))
                entry_deg_use = ctk.CTkEntry(row2, width=44, font=ctk.CTkFont(size=11, family="Consolas"))
                entry_deg_use.insert(0, "90")
                entry_deg_use.pack(side="left", padx=(0, 4))

                ctk.CTkButton(
                    row2,
                    text="Aplicar °",
                    width=66,
                    height=26,
                    fg_color="#0f766e",
                    hover_color="#115e59",
                    command=lambda i=idx: self.aplicar_recorrido_grados(i),
                ).pack(side="left", padx=(0, 10))

                var_inv = ctk.BooleanVar(value=False)
                chk_inv = ctk.CTkCheckBox(
                    row2,
                    text="Invertir",
                    variable=var_inv,
                    width=72,
                    checkbox_width=18,
                    checkbox_height=18,
                    font=ctk.CTkFont(size=11),
                    command=lambda i=idx: self._enviar_eje_a_placa(i),
                )
                chk_inv.pack(side="left", padx=(0, 6))

                ctk.CTkButton(
                    row2,
                    text="↺",
                    width=30,
                    height=26,
                    fg_color="#334155",
                    hover_color="#475569",
                    command=lambda i=idx: self.resetear_eje_local(i),
                ).pack(side="right")

                entry_min.bind("<Return>", lambda _e, i=idx: self._enviar_eje_a_placa(i))
                entry_max.bind("<Return>", lambda _e, i=idx: self._enviar_eje_a_placa(i))

                m_eje = re.search(r"(?:Eje|Slider)\s*(\d+)", nom, flags=re.IGNORECASE)
                hw_idx = (int(m_eje.group(1)) - 1) if (m_eje and 1 <= int(m_eje.group(1)) <= 6) else idx

                self.axis_controls.append(
                    {
                        "hw_idx": hw_idx,
                        "entry_nom": entry_nom,
                        "bar": bar,
                        "lbl_val": lbl_v,
                        "entry_min": entry_min,
                        "entry_max": entry_max,
                        "entry_deg_total": entry_deg_total,
                        "entry_deg_use": entry_deg_use,
                        "var_inv": var_inv,
                        "btn_auto": btn_auto,
                        "auto_active": False,
                        "auto_min": 1023,
                        "auto_max": 0,
                        "last_raw": 0,
                    }
                )

        if botones_det:
            ctk.CTkLabel(self.grid_container, text="🔘 Botones Digitales Activos", font=ctk.CTkFont(size=14, weight="bold"), text_color=PALETTE["success"]).pack(anchor="w", padx=10, pady=(14, 4))
            wrap = ctk.CTkFrame(self.grid_container, fg_color="transparent")
            wrap.pack(fill="x", padx=6, pady=4)
            for b_nom in botones_det:
                bf = ctk.CTkFrame(wrap, fg_color=PALETTE["bg_card_alt"], corner_radius=8)
                bf.pack(side="left", padx=5, pady=4)
                ctk.CTkLabel(bf, text=b_nom, font=ctk.CTkFont(size=10, weight="bold")).pack(padx=10, pady=(6, 2))
                cv = ctk.CTkCanvas(bf, width=36, height=36, bg=PALETTE["bg_card_alt"], highlightthickness=0)
                cv.pack(pady=(0, 6))
                circ = cv.create_oval(5, 5, 31, 31, fill="#333333", outline="#555555", width=2)
                self.botones_ui[b_nom] = {"canvas": cv, "circulo": circ}

        if encoders_det:
            ctk.CTkLabel(self.grid_container, text="🔄 Encoders y Rotativos Activos", font=ctk.CTkFont(size=14, weight="bold"), text_color=PALETTE["warning"]).pack(anchor="w", padx=10, pady=(14, 4))
            for enc_nom in sorted(encoders_det):
                ef = ctk.CTkFrame(self.grid_container, fg_color=PALETTE["bg_card_alt"], corner_radius=8)
                ef.pack(fill="x", padx=6, pady=4)
                sub = ctk.CTkFrame(ef, fg_color="transparent")
                sub.pack(fill="x", padx=12, pady=8)

                ctk.CTkLabel(sub, text=enc_nom, font=ctk.CTkFont(size=12, weight="bold"), width=180, anchor="w").pack(side="left", padx=(0, 10))
                cv = ctk.CTkCanvas(sub, width=70, height=45, bg=PALETTE["bg_card_alt"], highlightthickness=0)
                cv.pack(side="left", padx=(4, 12))
                f_izq = cv.create_polygon(20, 22, 4, 10, 4, 34, fill="#333333", outline="")
                f_der = cv.create_polygon(50, 22, 66, 10, 66, 34, fill="#333333", outline="")

                ctrl = ctk.CTkFrame(sub, fg_color="transparent")
                ctrl.pack(side="left", padx=10)
                bar_enc = ctk.CTkProgressBar(ctrl, width=200)
                bar_enc.pack(anchor="w", pady=(0, 4))
                bar_enc.set(0.0)
                sens = ctk.CTkSlider(ctrl, from_=1, to=5, number_of_steps=4, width=200)
                sens.set(1)
                sens.pack(anchor="w", pady=2)
                lbl_e = ctk.CTkLabel(ctrl, text="Valor: 0 / 250", font=ctk.CTkFont(size=11, family="Consolas"), text_color=PALETTE["accent"])
                lbl_e.pack(anchor="w")

                self.encoders_ui[enc_nom] = {
                    "canvas": cv,
                    "flecha_izq": f_izq,
                    "flecha_der": f_der,
                    "barra_senal": bar_enc,
                    "sensibilidad": sens,
                    "label_valor": lbl_e,
                }

        if not sliders_det and not botones_det and not encoders_det:
            ctk.CTkLabel(self.grid_container, text="⚠️ No hay componentes activos en 'Diseñar circuito'.", text_color=PALETTE["warning"]).pack(pady=30)

    # --- Helpers de calibración de ejes ---

    def _leer_params_eje(self, idx: int) -> tuple[int, int, int]:
        if idx < 0 or idx >= len(self.axis_controls):
            return (0, 1023, 0)
        ctrl = self.axis_controls[idx]
        try:
            mn = max(0, min(1023, int(float(ctrl["entry_min"].get().strip()))))
        except Exception:
            mn = 0
        try:
            mx = max(0, min(1023, int(float(ctrl["entry_max"].get().strip()))))
        except Exception:
            mx = 1023
        if mn == mx:
            mx = min(1023, mn + 1) if mn < 1023 else max(0, mn - 1)
        inv = 1 if ctrl["var_inv"].get() else 0
        return (mn, mx, inv)

    def _set_entry_int(self, entry: ctk.CTkEntry, val: int):
        entry.delete(0, "end")
        entry.insert(0, str(max(0, min(1023, int(val)))))

    def _calcular_calibrado(self, idx: int, raw: int) -> tuple[int, float]:
        mn, mx, inv = self._leer_params_eje(idx)
        if mn == mx:
            cal = 512
        elif mn < mx:
            cl = max(mn, min(mx, raw))
            cal = round((cl - mn) * 1023.0 / (mx - mn))
        else:
            cl = max(mx, min(mn, raw))
            cal = round((mn - cl) * 1023.0 / (mn - mx))
        if inv:
            cal = 1023 - cal
        cal = max(0, min(1023, int(cal)))
        return cal, cal / 1023.0

    def _send_serial_line(self, line: str) -> bool:
        if not (self.arduino and self.arduino.is_open):
            return False
        try:
            with self._serial_lock:
                self.arduino.write((line.strip() + "\n").encode("ascii", errors="ignore"))
                self.arduino.flush()
            return True
        except Exception:
            return False

    def _enviar_eje_a_placa(self, idx: int):
        if idx < 0 or idx >= len(self.axis_controls):
            return
        hw_idx = self.axis_controls[idx].get("hw_idx", idx)
        mn, mx, inv = self._leer_params_eje(idx)
        if self._send_serial_line(f"CAL:SET:{hw_idx},{mn},{mx},{inv}"):
            self.label_status_calib.configure(
                text=f"Eje {hw_idx + 1} aplicado en vivo ({mn}..{mx}). Pulsa 'Guardar en Placa (EEPROM)' para fijarlo.",
                text_color=PALETTE["accent"],
            )

    def fijar_min_eje(self, idx: int):
        if idx >= len(self.axis_controls):
            return
        raw = self.axis_controls[idx]["last_raw"]
        self._set_entry_int(self.axis_controls[idx]["entry_min"], raw)
        self._enviar_eje_a_placa(idx)

    def fijar_max_eje(self, idx: int):
        if idx >= len(self.axis_controls):
            return
        raw = self.axis_controls[idx]["last_raw"]
        self._set_entry_int(self.axis_controls[idx]["entry_max"], raw)
        self._enviar_eje_a_placa(idx)

    def alternar_auto_rango(self, idx: int):
        if idx >= len(self.axis_controls):
            return
        ctrl = self.axis_controls[idx]
        if not ctrl["auto_active"]:
            raw = ctrl["last_raw"]
            ctrl["auto_active"] = True
            ctrl["auto_min"] = raw
            ctrl["auto_max"] = raw
            self._set_entry_int(ctrl["entry_min"], raw)
            self._set_entry_int(ctrl["entry_max"], raw)
            ctrl["btn_auto"].configure(text="⏹ Parar Auto", fg_color=PALETTE["warning"], hover_color="#d97706")
            self.label_status_calib.configure(
                text=f"Auto-Rango activo en Eje {idx + 1}: mueve el eje de extremo a extremo y vuelve a pulsar 'Parar Auto'.",
                text_color=PALETTE["warning"],
            )
        else:
            ctrl["auto_active"] = False
            ctrl["btn_auto"].configure(text="🎯 Auto-Rango", fg_color="#334155", hover_color="#475569")
            self._enviar_eje_a_placa(idx)

    def aplicar_recorrido_grados(self, idx: int):
        if idx >= len(self.axis_controls):
            return
        ctrl = self.axis_controls[idx]
        try:
            deg_total = float(ctrl["entry_deg_total"].get().strip().replace(",", "."))
            deg_use = float(ctrl["entry_deg_use"].get().strip().replace(",", "."))
        except Exception:
            messagebox.showwarning("Grados inválidos", "Introduce números válidos en Pot° y Útil° (ej. 200 y 90).")
            return
        if deg_total <= 0 or deg_use <= 0 or deg_use > deg_total:
            messagebox.showwarning("Rango inválido", "Útil° debe ser mayor que 0 y menor o igual que Pot°.")
            return

        span = max(10, min(1023, int(round(1023.0 * (deg_use / deg_total)))))
        # Si la placa está conectada, centramos alrededor de la posición actual (o 512 si no)
        center = ctrl["last_raw"] if (self.arduino and self.arduino.is_open and 0 < ctrl["last_raw"] < 1023) else 512
        lo = max(0, min(1023 - span, center - (span // 2)))
        hi = lo + span

        self._set_entry_int(ctrl["entry_min"], lo)
        self._set_entry_int(ctrl["entry_max"], hi)
        self._enviar_eje_a_placa(idx)
        self.label_status_calib.configure(
            text=f"Eje {idx + 1}: {deg_use:.0f}° de {deg_total:.0f}° → rango ADC {lo}..{hi}. Pulsa 'Guardar en Placa (EEPROM)'.",
            text_color=PALETTE["accent"],
        )

    def resetear_eje_local(self, idx: int):
        if idx >= len(self.axis_controls):
            return
        ctrl = self.axis_controls[idx]
        ctrl["auto_active"] = False
        ctrl["btn_auto"].configure(text="🎯 Auto-Rango", fg_color="#334155", hover_color="#475569")
        self._set_entry_int(ctrl["entry_min"], 0)
        self._set_entry_int(ctrl["entry_max"], 1023)
        ctrl["var_inv"].set(False)
        self._enviar_eje_a_placa(idx)

    def leer_calibracion_placa(self):
        if not self._send_serial_line("CAL:GET"):
            self.label_status_calib.configure(text="Conecta primero la placa para leer su EEPROM.", text_color=PALETTE["warning"])

    def guardar_calibracion_en_placa(self):
        if not (self.arduino and self.arduino.is_open):
            messagebox.showwarning("Sin conexión", "Conecta primero el Arduino en el puerto COM para guardar la calibración en su EEPROM.")
            return
        for idx, ctrl in enumerate(self.axis_controls):
            if ctrl["auto_active"]:
                ctrl["auto_active"] = False
                ctrl["btn_auto"].configure(text="🎯 Auto-Rango", fg_color="#334155", hover_color="#475569")
            hw_idx = ctrl.get("hw_idx", idx)
            mn, mx, inv = self._leer_params_eje(idx)
            self._send_serial_line(f"CAL:SET:{hw_idx},{mn},{mx},{inv}")
            time.sleep(0.025)
        self._send_serial_line("CAL:SAVE")
        self.label_status_calib.configure(text="Enviando calibración a EEPROM de la placa…", text_color=PALETTE["accent"])

    def resetear_calibracion_placa(self):
        if not (self.arduino and self.arduino.is_open):
            for idx in range(len(self.axis_controls)):
                self.resetear_eje_local(idx)
            return
        if not messagebox.askyesno("Resetear EEPROM", "¿Restablecer todos los ejes de la placa a 0–1023 sin inversión?"):
            return
        self._send_serial_line("CAL:RESET")

    def _aplicar_cal_desde_placa(self, payload: str):
        partes = payload.split(";")
        for idx, ctrl in enumerate(self.axis_controls):
            hw_idx = ctrl.get("hw_idx", idx)
            if hw_idx >= len(partes):
                continue
            vals = partes[hw_idx].split(",")
            if len(vals) >= 3:
                try:
                    mn = int(vals[0])
                    mx = int(vals[1])
                    inv = int(vals[2]) != 0
                except Exception:
                    continue
                self._set_entry_int(ctrl["entry_min"], mn)
                self._set_entry_int(ctrl["entry_max"], mx)
                ctrl["var_inv"].set(inv)
        self.label_status_calib.configure(
            text=f"Conectado a {self.connected_port} — Calibración EEPROM cargada desde la placa.",
            text_color=PALETTE["success"],
        )

    def escanear_perfiles_existentes(self) -> list[str]:
        perfiles = ["Predeterminado"]
        try:
            for a in sorted(os.listdir(self.carpeta_perfiles)):
                if a.startswith("perfil_") and a.endswith(".json"):
                    n = a.replace("perfil_", "").replace(".json", "")
                    if n not in perfiles:
                        perfiles.append(n)
        except Exception:
            pass
        return perfiles

    def guardar_perfil_json(self):
        nombre = self.combo_perfiles.get().strip() or "Predeterminado"
        datos = {}
        for i, ctrl in enumerate(self.axis_controls):
            mn, mx, inv = self._leer_params_eje(i)
            datos[f"Slider_{i+1}"] = {
                "nombre": ctrl["entry_nom"].get(),
                "min": mn,
                "max": mx,
                "invert": bool(inv),
                "deg_total": ctrl["entry_deg_total"].get().strip(),
                "deg_use": ctrl["entry_deg_use"].get().strip(),
            }
        path = os.path.join(self.carpeta_perfiles, f"perfil_{nombre}.json")
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(datos, f, indent=4, ensure_ascii=False)
            self.combo_perfiles.configure(values=self.escanear_perfiles_existentes())
            messagebox.showinfo("Perfil Guardado", f"Perfil de calibración '{nombre}' guardado.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar: {e}")

    def cargar_perfil_json(self, nombre: str):
        path = os.path.join(self.carpeta_perfiles, f"perfil_{nombre}.json")
        if not os.path.isfile(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                datos = json.load(f)
            for idx, ctrl in enumerate(self.axis_controls):
                key = f"Slider_{idx+1}"
                if key in datos:
                    d = datos[key]
                    ctrl["entry_nom"].delete(0, "end")
                    ctrl["entry_nom"].insert(0, d.get("nombre", ""))
                    if "min" in d:
                        self._set_entry_int(ctrl["entry_min"], d["min"])
                    if "max" in d:
                        self._set_entry_int(ctrl["entry_max"], d["max"])
                    if "invert" in d:
                        ctrl["var_inv"].set(bool(d["invert"]))
                    if "deg_total" in d and str(d["deg_total"]).strip():
                        ctrl["entry_deg_total"].delete(0, "end")
                        ctrl["entry_deg_total"].insert(0, str(d["deg_total"]))
                    if "deg_use" in d and str(d["deg_use"]).strip():
                        ctrl["entry_deg_use"].delete(0, "end")
                        ctrl["entry_deg_use"].insert(0, str(d["deg_use"]))
                    if self.arduino and self.arduino.is_open:
                        self._enviar_eje_a_placa(idx)
        except Exception:
            pass

    def gestionar_conexion(self):
        if self.arduino and self.arduino.is_open:
            self.desconectar_hardware()
        else:
            puerto = extract_com_port(self.combo_com.get())
            if not puerto:
                return
            self.btn_conectar.configure(state="disabled", text="Buscando…")
            threading.Thread(target=self._conectar_async, args=(puerto,), daemon=True).start()

    def _conectar_async(self, puerto: str):
        try:
            tm = getattr(self.app_ctrl, "tm", None)
            if tm is not None:
                tm.pause_port(puerto, True)
                self._paused_tm_port = puerto
                time.sleep(0.35)
            self.arduino = serial.Serial(puerto, 115200, timeout=0.1)
            time.sleep(1.0)
            self.arduino.reset_input_buffer()
            self.connected_port = puerto
            try:
                self.after(0, self._on_conn_ok, puerto)
            except RuntimeError:
                pass
        except Exception:
            self.arduino = None
            self.connected_port = ""
            if self._paused_tm_port:
                tm = getattr(self.app_ctrl, "tm", None)
                if tm is not None:
                    tm.pause_port(self._paused_tm_port, False)
                self._paused_tm_port = ""
            try:
                self.after(0, self._on_conn_fail, puerto)
            except RuntimeError:
                pass

    def _on_conn_ok(self, puerto: str):
        self.btn_conectar.configure(state="normal", text="Desconectar", fg_color=PALETTE["danger"], hover_color=PALETTE["danger_hover"])
        self.label_status_calib.configure(text=f"Conectado a {puerto}. Leyendo calibración EEPROM…", text_color=PALETTE["success"])
        self.after(150, self.leer_calibracion_placa)

    def _on_conn_fail(self, puerto: str):
        self.btn_conectar.configure(state="normal", text="Conectar", fg_color=PALETTE["accent"], hover_color=PALETTE["accent_hover"])
        self.label_status_calib.configure(text=f"Error abriendo {puerto} (¿ocupado o desconectado?).", text_color=PALETTE["danger"])

    def desconectar_hardware(self):
        if self.arduino:
            try:
                if self.arduino.is_open:
                    self.arduino.close()
            except Exception:
                pass
        self.arduino = None
        self.connected_port = ""
        if self._paused_tm_port:
            tm = getattr(self.app_ctrl, "tm", None)
            if tm is not None:
                try:
                    tm.pause_port(self._paused_tm_port, False)
                except Exception:
                    pass
            self._paused_tm_port = ""
        try:
            self.after(0, self._ui_desconectado)
        except RuntimeError:
            pass

    def _ui_desconectado(self):
        if not self.ejecutando:
            return
        self.label_status_calib.configure(text="Estado: Desconectado.", text_color=PALETTE["warning"])
        self.btn_conectar.configure(state="normal", text="Conectar", fg_color=PALETTE["accent"], hover_color=PALETTE["accent_hover"])

    def _bucle_recepcion_datos(self):
        while self.ejecutando:
            if self.arduino and self.arduino.is_open:
                try:
                    if self.arduino.in_waiting > 300:
                        self.arduino.reset_input_buffer()
                    if self.arduino.in_waiting > 0:
                        linea = self.arduino.readline().decode("utf-8", errors="ignore").strip()
                        if linea.startswith("DATA:"):
                            valores = linea.replace("DATA:", "").split(",")
                            if len(valores) >= 8:
                                try:
                                    self.after(0, self._actualizar_ui_datos, valores)
                                except RuntimeError:
                                    return
                        elif linea.startswith("CAL:VAL:"):
                            payload = linea[8:]
                            try:
                                self.after(0, self._aplicar_cal_desde_placa, payload)
                            except RuntimeError:
                                return
                        elif linea == "CAL:SAVED":
                            try:
                                self.after(
                                    0,
                                    lambda: self.label_status_calib.configure(
                                        text="✅ Calibración guardada en EEPROM de la placa (Windows ya usa este rango).",
                                        text_color=PALETTE["success"],
                                    ),
                                )
                            except RuntimeError:
                                return
                        elif linea == "CAL:RESET_OK":
                            try:
                                self.after(
                                    0,
                                    lambda: self.label_status_calib.configure(
                                        text="↺ Calibración EEPROM de la placa restablecida a 0–1023.",
                                        text_color=PALETTE["warning"],
                                    ),
                                )
                            except RuntimeError:
                                return
                except Exception:
                    pass
            time.sleep(0.005)

    def _actualizar_ui_datos(self, valores: list[str]):
        try:
            slider_keys = self.sliders_detectados_orden or ["Eje 1 (A0)", "Eje 2 (A1)", "Eje 3 (A2)", "Eje 4 (A3)"]
            num_sliders = len(self.sliders_ui)
            for idx in range(num_sliders):
                ctrl = self.axis_controls[idx]
                hw_idx = ctrl.get("hw_idx", idx)
                val_idx = hw_idx if hw_idx < len(valores) else idx
                if val_idx < len(valores):
                    v_crudo = max(0, min(1023, int(valores[val_idx])))
                    ctrl["last_raw"] = v_crudo

                    if ctrl["auto_active"]:
                        if v_crudo < ctrl["auto_min"]:
                            ctrl["auto_min"] = v_crudo
                            self._set_entry_int(ctrl["entry_min"], v_crudo)
                        if v_crudo > ctrl["auto_max"]:
                            ctrl["auto_max"] = v_crudo
                            self._set_entry_int(ctrl["entry_max"], v_crudo)

                    cal_int, norm = self._calcular_calibrado(idx, v_crudo)
                    pct = int(round(norm * 100.0))
                    self.sliders_ui[idx].set(norm)
                    if idx < len(self.labels_valores):
                        self.labels_valores[idx].configure(text=f"Win: {pct:3d}% ({cal_int:4d}) | ADC: {v_crudo:4d}")
                    if idx < len(slider_keys):
                        self.app_ctrl.update_monitor_value(slider_keys[idx], f"Win: {pct}% (ADC {v_crudo})")

            if len(valores) >= 16:
                offset_enc = len(valores) - 6
                for i, (b_nom, b_dict) in enumerate(self.botones_ui.items()):
                    idx_val = num_sliders + i
                    if idx_val < offset_enc:
                        b_val = int(valores[idx_val])
                        b_dict["canvas"].itemconfig(b_dict["circulo"], fill="#28a745" if b_val == 1 else "#333333")
                        self.app_ctrl.update_monitor_value(b_nom, f"Estado: {'Activado' if b_val == 1 else 'Reposo'}")

                for i, (enc_nom, dict_enc) in enumerate(self.encoders_ui.items()):
                    idx_val = offset_enc + i
                    if idx_val < len(valores):
                        self._update_encoder_widget(enc_nom, dict_enc, int(valores[idx_val]))
            else:
                botones_orden = [
                    "Encoder 2 (Completo) Botón",
                    "Encoder 3 (Solo Botón)",
                    "Encoder 4 (Solo Botón)",
                    "Encoder 5 (Completo) Botón",
                ]
                for i, (b_nom, b_dict) in enumerate(self.botones_ui.items()):
                    idx_val = (4 + botones_orden.index(b_nom)) if b_nom in botones_orden else (4 + i)
                    if idx_val < len(valores):
                        b_val = int(valores[idx_val])
                        b_dict["canvas"].itemconfig(b_dict["circulo"], fill="#28a745" if b_val == 1 else "#333333")
                        self.app_ctrl.update_monitor_value(b_nom, f"Estado: {'Activado' if b_val == 1 else 'Reposo'}")

                if len(valores) >= 12:
                    enc_orden = ["Encoder 1 (Solo Rotor)", "Encoder 2 (Completo)", "Encoder 5 (Completo)", "Encoder 6 (Solo Rotor)"]
                    for i, enc_nom in enumerate(enc_orden):
                        idx_val = 8 + i
                        if enc_nom in self.encoders_ui and idx_val < len(valores):
                            self._update_encoder_widget(enc_nom, self.encoders_ui[enc_nom], int(valores[idx_val]))
        except Exception:
            pass

    def _update_encoder_widget(self, enc_nom: str, dict_enc: dict, val_enc: int):
        dict_enc["barra_senal"].set(max(0.0, min(1.0, val_enc / 250.0)))
        dict_enc["label_valor"].configure(text=f"Valor: {val_enc} / 250")
        prev = self._ultimos_enc_valores.get(enc_nom, val_enc)
        if val_enc > prev:
            dict_enc["canvas"].itemconfig(dict_enc["flecha_der"], fill="#28a745")
            self.after(120, lambda c=dict_enc["canvas"], f=dict_enc["flecha_der"]: c.itemconfig(f, fill="#333333"))
        elif val_enc < prev:
            dict_enc["canvas"].itemconfig(dict_enc["flecha_izq"], fill="#28a745")
            self.after(120, lambda c=dict_enc["canvas"], f=dict_enc["flecha_izq"]: c.itemconfig(f, fill="#333333"))
        self._ultimos_enc_valores[enc_nom] = val_enc

    def stop(self):
        self.ejecutando = False
        self.desconectar_hardware()


class MonitorView(ctk.CTkFrame):
    """Visualizador directo pin a pin del hardware activo en el Button Box."""

    def __init__(self, parent, app_ctrl):
        super().__init__(parent, fg_color="transparent")
        self.app_ctrl = app_ctrl
        self.vis_labels: dict[str, ctk.CTkLabel] = {}
        self._build_ui()
        self.actualizar_texto_visualizador()

    def _build_ui(self):
        hdr = make_card(self)
        hdr.pack(fill="x", padx=6, pady=(0, 8))
        ctk.CTkLabel(
            hdr,
            text="👁️ VISUALIZADOR EN TIEMPO REAL DE ENTRADAS Y PINES",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=PALETTE["accent"],
        ).pack(anchor="w", padx=16, pady=(12, 2))
        ctk.CTkLabel(
            hdr,
            text="Monitor directo de cada pin configurado en 'Diseñar circuito' cuando el Button Box está conectado en Calibración.",
            font=ctk.CTkFont(size=12),
            text_color=PALETTE["text_secondary"],
        ).pack(anchor="w", padx=16, pady=(0, 12))

        card = make_card(self)
        card.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.scroll = ctk.CTkScrollableFrame(card, fg_color="transparent", label_text="Estado de Entradas Físicas Detectadas")
        self.scroll.pack(fill="both", expand=True, padx=8, pady=8)

    def actualizar_texto_visualizador(self):
        for w in self.scroll.winfo_children():
            w.destroy()
        self.vis_labels.clear()
        for pin_n, chk, cb in self.app_ctrl.get_circuit_elements():
            if chk.get():
                func = cb.get()
                if func != "Libre":
                    row = ctk.CTkFrame(self.scroll, fg_color=PALETTE["bg_card_alt"], corner_radius=6)
                    row.pack(fill="x", pady=3, padx=6)
                    ctk.CTkLabel(row, text=f"Pin: {pin_n}", font=ctk.CTkFont(size=12, weight="bold"), width=180, anchor="w").pack(side="left", padx=12, pady=8)
                    ctk.CTkLabel(row, text=f"Función: {func}", font=ctk.CTkFont(size=12), width=300, anchor="w").pack(side="left", padx=10)
                    lbl = ctk.CTkLabel(row, text="Valor: --", font=ctk.CTkFont(size=12, family="Consolas", weight="bold"), text_color=PALETTE["success"], width=170, anchor="e")
                    lbl.pack(side="right", padx=14)
                    self.vis_labels[func] = lbl

    def set_value(self, key: str, text: str):
        if key in self.vis_labels:
            self.vis_labels[key].configure(text=text)

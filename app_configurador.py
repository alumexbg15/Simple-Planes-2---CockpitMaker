import customtkinter as ctk
import serial
import threading
import time
import json
import os
import subprocess
import sys
from PIL import Image, ImageTk

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class EcosistemaButtonBoxAvanzado(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Ecosistema Button Box - Calibración & Firmware (4 Sliders + 6 Encoders)")
        self.geometry("1200x850")
        self.minsize(1000, 700)
        self.resizable(True, True)
        
        # Permitir apertura en pantalla completa / maximizada automáticamente
        try:
            self.state("zoomed")
        except Exception:
            pass
        self.after(60, self._maximizar_ventana)

        # Atajos de teclado: F11 para modo pantalla completa total y Esc para salir
        self.bind("<F11>", self.alternar_pantalla_completa)
        self.bind("<Escape>", self.salir_pantalla_completa)
        
        self.arduino = None
        self.ejecutando = True
        
        # Carpetas de almacenamiento independientes
        self.carpeta_perfiles = "perfiles"
        if not os.path.exists(self.carpeta_perfiles):
            os.makedirs(self.carpeta_perfiles)
            
        self.carpeta_circuitos = os.path.join("firmware_buttonbox", "perfiles_circuitos")
        if not os.path.exists(self.carpeta_circuitos):
            os.makedirs(self.carpeta_circuitos)
        
        # Lista exhaustiva de pines soportados (Arduino Leonardo R3 y Arduino Pro Micro)
        self.pines_hardware = [
            {"pin": "Pin A0", "activo": True, "funcion": "Eje 1 (A0)"},
            {"pin": "Pin A1", "activo": True, "funcion": "Eje 2 (A1)"},
            {"pin": "Pin A2", "activo": True, "funcion": "Eje 3 (A2)"},
            {"pin": "Pin A3", "activo": True, "funcion": "Eje 4 (A3)"},
            {"pin": "Pin A4", "activo": False, "funcion": "Libre"},
            {"pin": "Pin A5", "activo": False, "funcion": "Libre"},
            {"pin": "Pin 0 (RX)", "activo": True, "funcion": "Encoder 1 A"},
            {"pin": "Pin 1 (TX)", "activo": True, "funcion": "Encoder 1 B"},
            {"pin": "Pin 2 (SDA / INT1)", "activo": True, "funcion": "Encoder 2 A"},
            {"pin": "Pin 3 (SCL / INT0)", "activo": True, "funcion": "Encoder 2 B"},
            {"pin": "Pin 4", "activo": True, "funcion": "Encoder 3 A"},
            {"pin": "Pin 5 (PWM)", "activo": True, "funcion": "Encoder 3 B"},
            {"pin": "Pin 6 (PWM)", "activo": True, "funcion": "Encoder 4 A"},
            {"pin": "Pin 7 (INT4)", "activo": True, "funcion": "Encoder 4 B"},
            {"pin": "Pin 8", "activo": True, "funcion": "Encoder 5 A"},
            {"pin": "Pin 9 (PWM)", "activo": True, "funcion": "Encoder 5 B"},
            {"pin": "Pin 10 (PWM)", "activo": True, "funcion": "Encoder 6 A"},
            {"pin": "Pin 11 (PWM)", "activo": True, "funcion": "Encoder 6 B"},
            {"pin": "Pin 12", "activo": True, "funcion": "Encoder 1 Botón"},
            {"pin": "Pin 13 (LED)", "activo": True, "funcion": "Encoder 2 Botón"},
            {"pin": "Pin 14 (MISO ICSP)", "activo": False, "funcion": "Libre"},
            {"pin": "Pin 15 (SCK ICSP)", "activo": True, "funcion": "Encoder 3 Botón"},
            {"pin": "Pin 16 (MOSI ICSP)", "activo": True, "funcion": "Encoder 4 Botón"},
        ]
        
        self.pines_preset_base = [dict(p) for p in self.pines_hardware]

        # --- TÍTULO PRINCIPAL GLOBAL ---
        self.label_titulo_global = ctk.CTkLabel(self, text="PANEL CENTRAL DE CONTROL DE HARDWARE", font=ctk.CTkFont(size=20, weight="bold"))
        self.label_titulo_global.pack(pady=10)

        # --- ESTRUCTURA DE PESTAÑAS (5 Pestañas) ---
        self.tab_view = ctk.CTkTabview(self)
        self.tab_view.pack(fill="both", expand=True, padx=15, pady=10)
        
        self.tab_circuito = self.tab_view.add("🛠️ Diseñar circuito")
        self.tab_firmware = self.tab_view.add("💻 Programador de Firmware")
        self.tab_pinout = self.tab_view.add("🔌 Plantilla Soldadura")
        self.tab_calibracion = self.tab_view.add("🎛️ Calibración")
        self.tab_visualizador = self.tab_view.add("👁️ Visualizador")
        
        # Construir contenido en orden lógico
        self.construir_pestaña_circuito()
        self.construir_pestaña_firmware()
        self.construir_pestaña_pinout()
        self.construir_pestaña_calibracion()
        self.construir_pestaña_visualizador()

        # --- MARCA DE AGUA DISCRETA ---
        self.lbl_marca_agua = ctk.CTkLabel(
            self, 
            text="Creado por Alumexbg15", 
            font=ctk.CTkFont(size=10, slant="italic"), 
            text_color=("gray70", "gray30")
        )
        self.lbl_marca_agua.place(relx=0.98, rely=0.98, anchor="se")

        # Historial de rotación para encoders
        self._ultimos_enc_valores = {}

        # Hilo de comunicación serie
        self.hilo_lectura = threading.Thread(target=self.bucle_recepcion_datos, daemon=True)
        self.hilo_lectura.start()
        
        self.protocol("WM_DELETE_WINDOW", self.al_cerrar)

    # =========================================================================
    # PESTAÑA 1: DISEÑAR CIRCUITO
    # =========================================================================
    def construir_pestaña_circuito(self):
        frame_circuito = ctk.CTkFrame(self.tab_circuito, fg_color="transparent")
        frame_circuito.pack(fill="both", expand=True, padx=10, pady=10)

        frame_perfiles_circuito = ctk.CTkFrame(frame_circuito)
        frame_perfiles_circuito.pack(fill="x", padx=5, pady=5)

        ctk.CTkLabel(frame_perfiles_circuito, text="Perfil de Circuito:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=10, pady=8)
        
        lista_presets = self.escanear_circuitos_existentes()
        self.combo_circuito = ctk.CTkComboBox(frame_perfiles_circuito, values=lista_presets, width=200, command=lambda val: self.sincronizar_selector_firmware(val))
        self.combo_circuito.pack(side="left", padx=5, pady=8)
        self.combo_circuito.set("Preset Fábrica (Base)")

        self.btn_cargar_circuito = ctk.CTkButton(frame_perfiles_circuito, text="📂 Cargar Circuito", fg_color="#1f6aa5", width=110, command=lambda: self.cargar_circuito_json(self.combo_circuito.get()))
        self.btn_cargar_circuito.pack(side="left", padx=5, pady=8)

        self.btn_guardar_circuito = ctk.CTkButton(frame_perfiles_circuito, text="💾 Guardar Nuevo Circuito", fg_color="#28a745", hover_color="#218838", width=150, command=self.guardar_circuito_json)
        self.btn_guardar_circuito.pack(side="right", padx=10, pady=8)

        info_frame = ctk.CTkFrame(frame_circuito)
        info_frame.pack(fill="x", padx=5, pady=5)

        ctk.CTkLabel(info_frame, text="⚡ CONFIGURACIÓN FÍSICA - 4 SLIDERS Y 6 ROTATIVOS", font=ctk.CTkFont(size=14, weight="bold"), text_color="#3b8ed0").pack(anchor="w", padx=15, pady=(6, 2))
        
        specs_texto = (
            "• Entradas Analógicas: 4 (A0 a A3) para los Sliders.\n"
            "• Pines Digitales E/S: Mapeo exacto para los 6 Encoders (Rotor, Botón y Completos)."
        )
        ctk.CTkLabel(info_frame, text=specs_texto, font=ctk.CTkFont(size=11, family="Consolas"), justify="left").pack(anchor="w", padx=15, pady=(0, 6))

        scroll_pines = ctk.CTkScrollableFrame(frame_circuito, label_text="Asignación y Mapeo de Pines Físicos")
        scroll_pines.pack(fill="both", expand=True, padx=5, pady=5)

        header_frame = ctk.CTkFrame(scroll_pines, fg_color="transparent")
        header_frame.pack(fill="x", pady=2)
        ctk.CTkLabel(header_frame, text="Estado / Activo", font=ctk.CTkFont(weight="bold"), width=120).pack(side="left", padx=10)
        ctk.CTkLabel(header_frame, text="Pin Físico (Leonardo / Pro Micro)", font=ctk.CTkFont(weight="bold"), width=180, anchor="w").pack(side="left", padx=10)
        ctk.CTkLabel(header_frame, text="Función Asignada", font=ctk.CTkFont(weight="bold"), width=320, anchor="w").pack(side="left", padx=10)

        self.elementos_circuito_ui = []

        funciones_disponibles = [
            # --- Sin asignar ---
            "Libre",
            # --- Sliders / Ejes Analógicos (1 a 6) ---
            "Eje 1 (A0)", "Eje 2 (A1)", "Eje 3 (A2)", "Eje 4 (A3)", "Eje 5 (A4)", "Eje 6 (A5)",
            "Slider 1 (Eje X)", "Slider 2 (Eje Y)", "Slider 3 (Rx)", "Slider 4 (Ry)",
            # --- Encoders 1 a 6 (A, B y Botón Switch) ---
            "Encoder 1 A", "Encoder 1 B", "Encoder 1 Botón",
            "Encoder 2 A", "Encoder 2 B", "Encoder 2 Botón",
            "Encoder 3 A", "Encoder 3 B", "Encoder 3 Botón",
            "Encoder 4 A", "Encoder 4 B", "Encoder 4 Botón",
            "Encoder 5 A", "Encoder 5 B", "Encoder 5 Botón",
            "Encoder 6 A", "Encoder 6 B", "Encoder 6 Botón",
            # --- Botones Directos (1-10) ---
            "Botón 1", "Botón 2", "Botón 3", "Botón 4", "Botón 5",
            "Botón 6", "Botón 7", "Botón 8", "Botón 9", "Botón 10",
            # --- Botones Toggle con LED (interruptor ON/OFF) ---
            "Botón Toggle 1 (con LED)", "Botón Toggle 2 (con LED)",
            "Botón Toggle 3 (con LED)", "Botón Toggle 4 (con LED)",
            # --- Matriz de pulsadores (opcional) ---
            "Matriz Fila 0 (SW1, SW2, SW3)", "Matriz Fila 1 (SW4, SW5, SW6)",
            "Matriz Columna 0 (SW1, SW4)", "Matriz Columna 1 (SW2, SW5)", "Matriz Columna 2 (SW3, SW6)",
            # --- Otros ---
            "LED Indicador",
            # --- Compatibilidad perfiles anteriores ---
            "Encoder 1 (Solo Rotor) A", "Encoder 1 (Solo Rotor) B",
            "Encoder 2 (Completo) A", "Encoder 2 (Completo) B", "Encoder 2 (Completo) Botón",
            "Encoder 3 (Solo Botón)", "Encoder 4 (Solo Botón)",
            "Encoder 5 (Completo) A", "Encoder 5 (Completo) B", "Encoder 5 (Completo) Botón",
            "Encoder 6 (Solo Rotor) A", "Encoder 6 (Solo Rotor) B",
        ]

        for item in self.pines_hardware:
            row = ctk.CTkFrame(scroll_pines, fg_color="transparent")
            row.pack(fill="x", pady=3)

            chk_var = ctk.BooleanVar(value=item["activo"])
            chk = ctk.CTkCheckBox(row, text="", variable=chk_var, width=40, command=self.actualizar_sistemas_dependientes)
            chk.pack(side="left", padx=25)

            lbl_pin = ctk.CTkLabel(row, text=item["pin"], font=ctk.CTkFont(size=12, weight="bold"), width=180, anchor="w")
            lbl_pin.pack(side="left", padx=10)

            combo_func = ctk.CTkComboBox(row, values=funciones_disponibles, width=320, command=lambda val: self.actualizar_sistemas_dependientes())
            combo_func.set(item["funcion"])
            combo_func.pack(side="left", padx=10)

            self.elementos_circuito_ui.append((item["pin"], chk_var, combo_func))

    def actualizar_sistemas_dependientes(self):
        self.actualizar_texto_pinout_dinamico()
        if hasattr(self, 'reconstruir_grid_calibracion'):
            self.reconstruir_grid_calibracion()
        if hasattr(self, 'actualizar_texto_visualizador'):
            self.actualizar_texto_visualizador()

    def escanear_circuitos_existentes(self):
        presets = ["Preset Fábrica (Base)"]
        try:
            if os.path.exists(self.carpeta_circuitos):
                for archivo in os.listdir(self.carpeta_circuitos):
                    if archivo.startswith("circuito_") and archivo.endswith(".json"):
                        nombre_limpio = archivo.replace("circuito_", "").replace(".json", "")
                        if nombre_limpio not in presets:
                            presets.append(nombre_limpio)
        except:
            pass
        return presets

    def sincronizar_selector_firmware(self, valor):
        if hasattr(self, 'combo_circuito_firmware'):
            self.combo_circuito_firmware.set(valor)

    def guardar_circuito_json(self):
        nombre = self.combo_circuito.get().strip()
        if not nombre or nombre == "Preset Fábrica (Base)":
            nombre = "Mi_ButtonBox"

        datos_circuito = []
        for pin_nombre, chk_var, combo_func in self.elementos_circuito_ui:
            datos_circuito.append({
                "pin": pin_nombre,
                "activo": chk_var.get(),
                "funcion": combo_func.get()
            })

        filename = os.path.join(self.carpeta_circuitos, f"circuito_{nombre}.json")
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(datos_circuito, f, indent=4)
            
            nuevos_presets = self.escanear_circuitos_existentes()
            self.combo_circuito.configure(values=nuevos_presets)
            self.combo_circuito.set(nombre)
            if hasattr(self, 'combo_circuito_firmware'):
                self.combo_circuito_firmware.configure(values=nuevos_presets)
                self.combo_circuito_firmware.set(nombre)
        except:
            pass

    def cargar_circuito_json(self, nombre):
        if nombre == "Preset Fábrica (Base)":
            for idx, item in enumerate(self.pines_preset_base):
                if idx < len(self.elementos_circuito_ui):
                    pin_nombre, chk_var, combo_func = self.elementos_circuito_ui[idx]
                    chk_var.set(item["activo"])
                    combo_func.set(item["funcion"])
            if hasattr(self, 'seg_placa_pinout'):
                self.seg_placa_pinout.set("Arduino Leonardo R3")
                self.cambiar_imagen_pinout("Arduino Leonardo R3")
            self.actualizar_sistemas_dependientes()
            return

        filename = os.path.join(self.carpeta_circuitos, f"circuito_{nombre}.json")
        if os.path.exists(filename):
            try:
                with open(filename, 'r', encoding='utf-8') as f:
                    datos_cargados = json.load(f)
                
                # Desactivar todos inicialmente
                for pin_nombre, chk_var, combo_func in self.elementos_circuito_ui:
                    chk_var.set(False)
                    combo_func.set("Libre")

                # Asignar comparando los identificadores de pines
                for item_guardado in datos_cargados:
                    pin_g = item_guardado.get("pin", "")
                    # Extraer identificador clave (ej: "A0", "2", "14")
                    import re
                    m = re.search(r'Pin\s+([A-Za-z0-9]+)', pin_g)
                    clave = m.group(1) if m else pin_g

                    for pin_nombre, chk_var, combo_func in self.elementos_circuito_ui:
                        m_ui = re.search(r'Pin\s+([A-Za-z0-9]+)', pin_nombre)
                        clave_ui = m_ui.group(1) if m_ui else pin_nombre
                        if clave.upper() == clave_ui.upper():
                            chk_var.set(item_guardado.get("activo", False))
                            combo_func.set(item_guardado.get("funcion", "Libre"))
                            break

                if "Leonardo" in nombre:
                    if hasattr(self, 'seg_placa_pinout'):
                        self.seg_placa_pinout.set("Arduino Leonardo R3")
                        self.cambiar_imagen_pinout("Arduino Leonardo R3")
                else:
                    if hasattr(self, 'seg_placa_pinout'):
                        self.seg_placa_pinout.set("Arduino Pro Micro")
                        self.cambiar_imagen_pinout("Arduino Pro Micro")

                self.actualizar_sistemas_dependientes()
            except Exception as e:
                pass

    # =========================================================================
    # PESTAÑA 2: PROGRAMADOR DE FIRMWARE
    # =========================================================================
    def construir_pestaña_firmware(self):
        frame = ctk.CTkFrame(self.tab_firmware)
        frame.pack(fill="both", expand=True, padx=15, pady=15)
        
        ctk.CTkLabel(frame, text="REPROGRAMACIÓN DE PLACA ARDUINO PRO MICRO", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=10)
        ctk.CTkLabel(frame, text="Hardware seleccionado: Arduino Pro Micro / Leonardo (USB)").pack(anchor="w", padx=40, pady=5)
        
        ctk.CTkLabel(frame, text="Perfil de Circuito a Aplicar:").pack(anchor="w", padx=40, pady=(10, 2))
        lista_presets = self.escanear_circuitos_existentes()
        self.combo_circuito_firmware = ctk.CTkComboBox(frame, values=lista_presets, width=320)
        self.combo_circuito_firmware.pack(anchor="w", padx=40, pady=5)
        self.combo_circuito_firmware.set(self.combo_circuito.get() if hasattr(self, 'combo_circuito') else "Preset Fábrica (Base)")

        ctk.CTkLabel(frame, text="Puerto COM para el flasheo:").pack(anchor="w", padx=40, pady=(10, 2))
        self.entry_com_flash = ctk.CTkEntry(frame, width=120)
        self.entry_com_flash.pack(anchor="w", padx=40, pady=5)
        self.entry_com_flash.insert(0, "COM12")
        
        self.btn_instalar = ctk.CTkButton(frame, text="🚀 Generar Firmware y Grabar", fg_color="#1f6aa5", height=38, font=ctk.CTkFont(weight="bold"), command=self.iniciar_flasheo_hilo)
        self.btn_instalar.pack(pady=15)
        
        self.txt_consola = ctk.CTkTextbox(frame, height=180, font=ctk.CTkFont(family="Consolas"))
        self.txt_consola.pack(fill="both", expand=True, padx=40, pady=5)
        self.txt_consola.insert("0.0", "Línea de comandos lista para generar código y cargar firmware...\n")
        self.txt_consola.configure(state="disabled")

    def iniciar_flasheo_hilo(self):
        threading.Thread(target=self.ejecutar_instalacion_firmware, daemon=True).start()

    def log_consola(self, texto):
        self.after(0, self._append_log, texto)

    def _append_log(self, texto):
        if hasattr(self, 'txt_consola'):
            self.txt_consola.configure(state="normal")
            self.txt_consola.insert("end", f"[{time.strftime('%H:%M:%S')}] {texto}\n")
            self.txt_consola.see("end")
            self.txt_consola.configure(state="disabled")

    def generar_codigo_arduino_dinamico(self):
        ruta_firmware_dir = "firmware_buttonbox"
        if not os.path.exists(ruta_firmware_dir):
            os.makedirs(ruta_firmware_dir)

        import re
        def parsear_pin(pin_texto):
            m = re.search(r'Pin\s+([A-Za-z0-9]+)', pin_texto)
            if m:
                return m.group(1)
            partes = pin_texto.replace("Pin", "").strip().split()
            return partes[0] if partes else "-1"

        tiene_matriz = False
        if hasattr(self, 'elementos_circuito_ui') and self.elementos_circuito_ui:
            tiene_matriz = any("Matriz" in combo_func.get() for _, chk, combo_func in self.elementos_circuito_ui if chk.get())

        if tiene_matriz:
            ruta_leonardo = os.path.join("version_leonardo_r3", "firmware_leonardo_r3", "firmware_leonardo_r3.ino")
            if os.path.exists(ruta_leonardo):
                with open(ruta_leonardo, "r", encoding="utf-8") as f_src:
                    codigo_ino = f_src.read()
                nombre_archivo_ino = os.path.join(ruta_firmware_dir, "firmware_buttonbox.ino")
                with open(nombre_archivo_ino, "w", encoding="utf-8") as f:
                    f.write(codigo_ino)
                return

        # Mapeo por defecto (Leonardo R3: A0-A3 Sliders, 0-11 Encoders 1..6, 12/13/15/16 Botones)
        pines_sliders = {1: "A0", 2: "A1", 3: "A2", 4: "A3", 5: "-1", 6: "-1"}
        pines_encoders = {
            1: {"a": "0", "b": "1"},
            2: {"a": "2", "b": "3"},
            3: {"a": "4", "b": "5"},
            4: {"a": "6", "b": "7"},
            5: {"a": "8", "b": "9"},
            6: {"a": "10", "b": "11"},
        }
        botones_activos = []  # lista de (nombre_func, pin_num)

        if hasattr(self, 'elementos_circuito_ui') and self.elementos_circuito_ui:
            # Limpiar defaults si leemos de la UI
            pines_sliders = {i: "-1" for i in range(1, 7)}
            pines_encoders = {i: {"a": "-1", "b": "-1"} for i in range(1, 7)}

            for pin_nombre, chk_var, combo_func in self.elementos_circuito_ui:
                activo = chk_var.get()
                func = combo_func.get()
                if not activo or func == "Libre":
                    continue
                pin_num = parsear_pin(pin_nombre)

                if "Eje 1" in func or "Slider 1" in func: pines_sliders[1] = pin_num
                elif "Eje 2" in func or "Slider 2" in func: pines_sliders[2] = pin_num
                elif "Eje 3" in func or "Slider 3" in func: pines_sliders[3] = pin_num
                elif "Eje 4" in func or "Slider 4" in func: pines_sliders[4] = pin_num
                elif "Eje 5" in func: pines_sliders[5] = pin_num
                elif "Eje 6" in func: pines_sliders[6] = pin_num
                elif "Botón" in func or "Boton" in func:
                    botones_activos.append((func, pin_num))
                elif "Encoder" in func:
                    m_enc = re.search(r'Encoder\s+(\d+)', func)
                    if m_enc:
                        idx_e = int(m_enc.group(1))
                        if 1 <= idx_e <= 6:
                            if func.rstrip().endswith("A") or " A" in func:
                                pines_encoders[idx_e]["a"] = pin_num
                            elif func.rstrip().endswith("B") or " B" in func:
                                pines_encoders[idx_e]["b"] = pin_num

        # Ordenar botones igual que en Calibración (orden natural por número)
        def clave_natural(texto):
            return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', texto)]

        botones_activos.sort(key=lambda par: clave_natural(par[0]))
        num_btns = len(botones_activos)
        num_btn_slots = max(6, num_btns)
        pines_btn_array = [b[1] for b in botones_activos] + ["-1"] * (num_btn_slots - num_btns)
        btn_array_str = ", ".join(pines_btn_array)

        tiene_eje5_6 = (pines_sliders[5] != "-1" or pines_sliders[6] != "-1")
        z_enable = "true" if tiene_eje5_6 else "false"
        num_sliders_envio = 6 if tiene_eje5_6 else 4

        codigo_ino = f"""/* 
  Firmware dinámico: hasta 6 Sliders (0-1023) + {num_btns} Botones + 6 Encoders Rotativos
  Generado automáticamente por Ecosistema Button Box
*/
#include <Joystick.h>

Joystick_ Joystick(JOYSTICK_DEFAULT_REPORT_ID, JOYSTICK_TYPE_JOYSTICK,
  32, 0,                  // 32 botones, 0 hat switches
  true, true, {z_enable},       // X, Y, Z
  true, true, {z_enable});      // Rx, Ry, Rz

// Pines Analógicos (Sliders / Ejes)
const int pinSliders[6] = {{{pines_sliders[1]}, {pines_sliders[2]}, {pines_sliders[3]}, {pines_sliders[4]}, {pines_sliders[5]}, {pines_sliders[6]}}};
const int NUM_SLIDERS_ENVIO = {num_sliders_envio};

// Pines Botones Digitales ({num_btn_slots} slots)
const int NUM_BTNS = {num_btn_slots};
const int pinBotones[{num_btn_slots}] = {{{btn_array_str}}};

// Pines Encoders Rotativos (Canales A y B para 6 Encoders)
const int pinEncA[6] = {{{pines_encoders[1]['a']}, {pines_encoders[2]['a']}, {pines_encoders[3]['a']}, {pines_encoders[4]['a']}, {pines_encoders[5]['a']}, {pines_encoders[6]['a']}}};
const int pinEncB[6] = {{{pines_encoders[1]['b']}, {pines_encoders[2]['b']}, {pines_encoders[3]['b']}, {pines_encoders[4]['b']}, {pines_encoders[5]['b']}, {pines_encoders[6]['b']}}};

int lastState[6] = {{0, 0, 0, 0, 0, 0}};
int encPos[6] = {{125, 125, 125, 125, 125, 125}};
unsigned long lastSerialTime = 0;

void setup() {{
  Serial.begin(115200);
  Joystick.begin();

  Joystick.setXAxisRange(0, 1023);
  Joystick.setYAxisRange(0, 1023);
  Joystick.setRxAxisRange(0, 1023);
  Joystick.setRyAxisRange(0, 1023);
  if (NUM_SLIDERS_ENVIO > 4) {{
    Joystick.setZAxisRange(0, 1023);
    Joystick.setRzAxisRange(0, 1023);
  }}

  // Configuración de Botones con resistencia PULLUP interna
  for (int i = 0; i < NUM_BTNS; i++) {{
    if (pinBotones[i] >= 0) pinMode(pinBotones[i], INPUT_PULLUP);
  }}

  // Configuración de los 6 Encoders Rotativos
  for (int i = 0; i < 6; i++) {{
    if (pinEncA[i] >= 0 && pinEncB[i] >= 0) {{
      pinMode(pinEncA[i], INPUT_PULLUP);
      pinMode(pinEncB[i], INPUT_PULLUP);
      lastState[i] = (digitalRead(pinEncA[i]) << 1) | digitalRead(pinEncB[i]);
    }}
  }}
}}

void procesarEncoder(int idx, int btnCW, int btnCCW) {{
  int pinA = pinEncA[idx];
  int pinB = pinEncB[idx];
  if (pinA < 0 || pinB < 0) return;
  int a = digitalRead(pinA);
  int b = digitalRead(pinB);
  int state = (a << 1) | b;
  if (state != lastState[idx]) {{
    int sum = (lastState[idx] << 2) | state;
    if (sum == 0b1101 || sum == 0b0100 || sum == 0b0010 || sum == 0b1011) {{
      if (encPos[idx] < 250) encPos[idx] += 2;
      if (btnCW >= 0) {{
        Joystick.setButton(btnCW, 1);
        delayMicroseconds(60);
        Joystick.setButton(btnCW, 0);
      }}
    }} else if (sum == 0b1110 || sum == 0b0111 || sum == 0b0001 || sum == 0b1000) {{
      if (encPos[idx] > 0) encPos[idx] -= 2;
      if (btnCCW >= 0) {{
        Joystick.setButton(btnCCW, 1);
        delayMicroseconds(60);
        Joystick.setButton(btnCCW, 0);
      }}
    }}
    lastState[idx] = state;
  }}
}}

void loop() {{
  // 1. Lectura de Sliders / Ejes Analógicos
  int s[6];
  for (int i = 0; i < 6; i++) {{
    s[i] = (pinSliders[i] >= 0) ? analogRead(pinSliders[i]) : 0;
  }}

  Joystick.setXAxis(s[0]);
  Joystick.setYAxis(s[1]);
  Joystick.setRxAxis(s[2]);
  Joystick.setRyAxis(s[3]);
  if (NUM_SLIDERS_ENVIO > 4) {{
    Joystick.setZAxis(s[4]);
    Joystick.setRzAxis(s[5]);
  }}

  // 2. Lectura de Botones Digitales (PULLUP -> Activo en LOW)
  int b[{num_btn_slots}];
  for (int i = 0; i < NUM_BTNS; i++) {{
    b[i] = (pinBotones[i] >= 0) ? !digitalRead(pinBotones[i]) : 0;
    Joystick.setButton(i, b[i]);
  }}

  // 3. Lectura de los 6 Encoders Rotativos (Botones virtuales 12..23 para CW/CCW)
  for (int i = 0; i < 6; i++) {{
    procesarEncoder(i, 12 + (i * 2), 12 + (i * 2) + 1);
  }}

  // 4. Telemetría Serie a frecuencia controlada (~40 Hz, cada 25 ms)
  unsigned long now = millis();
  if (now - lastSerialTime >= 25) {{
    lastSerialTime = now;
    Serial.print("DATA:");
    for (int i = 0; i < NUM_SLIDERS_ENVIO; i++) {{
      Serial.print(s[i]); Serial.print(",");
    }}
    for (int i = 0; i < NUM_BTNS; i++) {{
      Serial.print(b[i]); Serial.print(",");
    }}
    for (int i = 0; i < 6; i++) {{
      Serial.print(encPos[i]);
      if (i < 5) Serial.print(",");
    }}
    Serial.println();
  }}
}}
"""
        nombre_archivo_ino = os.path.join(ruta_firmware_dir, "firmware_buttonbox.ino")
        with open(nombre_archivo_ino, "w", encoding="utf-8") as f:
            f.write(codigo_ino)

    def ejecutar_instalacion_firmware(self):
        self.desconectar_hardware()
        self.after(0, lambda: self.btn_instalar.configure(state="disabled", text="Generando código..."))
        
        perfil_seleccionado = self.combo_circuito_firmware.get()
        self.log_consola(f"Aplicando perfil de circuito: '{perfil_seleccionado}'")
        
        self.log_consola("Sincronizando 'Diseñar circuito' con el código fuente...")
        try:
            self.generar_codigo_arduino_dinamico()
            self.log_consola("✅ Código fuente .ino generado correctamente con mapeo dinámico.")
        except Exception as e:
            self.log_consola(f"⚠️ Aviso generando código: {e}")

        # Pequeña pausa para permitir que el SO libere el descriptor del puerto serie
        time.sleep(0.5)

        puerto = self.entry_com_flash.get().strip()
        fqbn = "arduino:avr:leonardo"
        ruta_codigo = "firmware_buttonbox/"
        
        comando_cli = "arduino-cli"
        posibles_rutas = []
        if hasattr(sys, '_MEIPASS'):
            posibles_rutas.append(os.path.join(sys._MEIPASS, "bin", "arduino-cli.exe"))
            posibles_rutas.append(os.path.join(sys._MEIPASS, "arduino-cli.exe"))
        posibles_rutas.append(os.path.join(os.getcwd(), "bin", "arduino-cli.exe"))
        posibles_rutas.append(os.path.join(os.getcwd(), "arduino-cli.exe"))
        
        for ruta in posibles_rutas:
            if os.path.exists(ruta):
                comando_cli = f'"{ruta}"'
                break

        self.log_consola("Compilando firmware para Arduino Pro Micro...")
        try:
            cmd_compile = f'{comando_cli} compile --fqbn {fqbn} {ruta_codigo}'
            res_compile = subprocess.run(cmd_compile, shell=True, capture_output=True, text=True)
            
            if res_compile.returncode != 0:
                self.log_consola(f"❌ Error Compilación:\n{res_compile.stderr}")
                self.after(0, lambda: self.btn_instalar.configure(state="normal", text="🚀 Generar Firmware y Grabar"))
                return
            
            self.log_consola(f"Subiendo binarios al dispositivo por el puerto {puerto}...")
            cmd_upload = f'{comando_cli} upload -p {puerto} --fqbn {fqbn} {ruta_codigo}'
            res_upload = subprocess.run(cmd_upload, shell=True, capture_output=True, text=True)
            if res_upload.returncode == 0:
                self.log_consola("¡Éxito total! Tu placa ha sido reprogramada con tu diseño personalizado.")
            else:
                self.log_consola(f"❌ Error de Carga:\n{res_upload.stderr}")
        except Exception as ex:
            self.log_consola(f"Error crítico ejecutando CLI: {ex}")
            
        self.after(0, lambda: self.btn_instalar.configure(state="normal", text="🚀 Generar Firmware y Grabar"))

    # =========================================================================
    # PESTAÑA 3: PLANTILLA SOLDADURA (PINOUT)
    # =========================================================================
    def construir_pestaña_pinout(self):
        self.frame_principal_pinout = ctk.CTkFrame(self.tab_pinout, fg_color="transparent")
        self.frame_principal_pinout.pack(fill="both", expand=True, padx=10, pady=10)

        ctk.CTkLabel(self.frame_principal_pinout, text="GUÍA DE CONEXIÓN Y SOLDADURA (ARDUINO LEONARDO R3 / PRO MICRO)", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=5)

        columns_frame = ctk.CTkFrame(self.frame_principal_pinout, fg_color="transparent")
        columns_frame.pack(fill="both", expand=True, padx=5, pady=5)

        left_col = ctk.CTkFrame(columns_frame, fg_color="transparent")
        left_col.pack(side="left", fill="both", expand=True, padx=5)

        # Selector de diagrama de placa
        selector_frame = ctk.CTkFrame(left_col, fg_color="transparent")
        selector_frame.pack(fill="x", pady=(0, 6))
        self.seg_placa_pinout = ctk.CTkSegmentedButton(
            selector_frame,
            values=["Arduino Leonardo R3", "Arduino Pro Micro"],
            command=self.cambiar_imagen_pinout
        )
        self.seg_placa_pinout.pack(fill="x", padx=10)
        self.seg_placa_pinout.set("Arduino Leonardo R3")

        self.lbl_imagen_pinout = ctk.CTkLabel(left_col, text="")
        self.lbl_imagen_pinout.pack(pady=5)
        self.cambiar_imagen_pinout("Arduino Leonardo R3")

        self.right_col_pinout = ctk.CTkFrame(columns_frame)
        self.right_col_pinout.pack(side="right", fill="both", expand=True, padx=5, pady=5)

        ctk.CTkLabel(self.right_col_pinout, text="📌 PINES ACTIVOS A SOLDAR (SEGÚN TU CIRCUITO)", font=ctk.CTkFont(size=14, weight="bold"), text_color="#28a745").pack(pady=10)

        self.lbl_guia_pinout = ctk.CTkLabel(self.right_col_pinout, text="", font=ctk.CTkFont(size=12, family="Consolas"), justify="left", anchor="w")
        self.lbl_guia_pinout.pack(fill="both", expand=True, padx=15, pady=5)

        self.actualizar_texto_pinout_dinamico()

    def cambiar_imagen_pinout(self, seleccion):
        relativo = os.path.join("docs", "pinout_leonardo_r3.png") if "Leonardo" in seleccion else os.path.join("sources", "graphics", "pinout_promicro.png")
        directorio_script = os.path.dirname(os.path.abspath(__file__))
        ruta_script = os.path.join(directorio_script, relativo)
        if hasattr(sys, '_MEIPASS'):
            ruta_temp = os.path.join(sys._MEIPASS, relativo)
            if os.path.exists(ruta_temp):
                ruta_script = ruta_temp
        if not os.path.exists(ruta_script):
            ruta_script = os.path.abspath(relativo)

        if os.path.exists(ruta_script):
            try:
                img_pil = Image.open(ruta_script)
                ancho = 420 if "Leonardo" in seleccion else 360
                alto = 460
                img_pil = img_pil.resize((ancho, alto), Image.Resampling.LANCZOS)
                self.img_pinout = ctk.CTkImage(light_image=img_pil, dark_image=img_pil, size=(ancho, alto))
                self.lbl_imagen_pinout.configure(image=self.img_pinout, text="")
            except Exception as e:
                self.lbl_imagen_pinout.configure(image=None, text=f"Error cargando imagen: {e}")
        else:
            self.lbl_imagen_pinout.configure(image=None, text=f"⚠️ No se encuentra:\n{ruta_script}")

    def actualizar_texto_pinout_dinamico(self):
        if not hasattr(self, 'elementos_circuito_ui') or not self.elementos_circuito_ui:
            return

        sliders_activos = []
        botones_activos = []
        encoders_activos = []
        matriz_activos = []
        otros_activos = []

        for pin_nombre, chk_var, combo_func in self.elementos_circuito_ui:
            if chk_var.get():
                func = combo_func.get()
                if func != "Libre":
                    if "Slider" in func or "Eje" in func:
                        sliders_activos.append(f"• {pin_nombre} ➔ {func}")
                    elif "Matriz" in func:
                        matriz_activos.append(f"• {pin_nombre} ➔ {func}")
                    elif "Botón" in func or "Boton" in func:
                        botones_activos.append(f"• {pin_nombre} ➔ {func}")
                    elif "Encoder" in func:
                        encoders_activos.append(f"• {pin_nombre} ➔ {func}")
                    else:
                        otros_activos.append(f"• {pin_nombre} ➔ {func}")

        texto_armado = ""
        if sliders_activos:
            texto_armado += "🟢 SLIDERS / EJES ANALÓGICOS:\n" + "\n".join(sliders_activos) + "\n\n"
        if matriz_activos:
            texto_armado += "🟢 MATRIZ 2x3 DE PULSADORES (6 BOTONES EN 5 PINES):\n" + "\n".join(matriz_activos) + "\n\n"
        if botones_activos:
            texto_armado += "🟢 BOTONES DIGITALES DIRECTOS:\n" + "\n".join(botones_activos) + "\n\n"
        if encoders_activos:
            texto_armado += "🟢 ENCODERS Y ROTATIVOS (6 UNIDADES):\n" + "\n".join(encoders_activos) + "\n\n"
        if otros_activos:
            texto_armado += "🟢 OTROS COMPONENTES:\n" + "\n".join(otros_activos) + "\n\n"

        texto_armado += (
            "⚡ ALIMENTACIÓN Y COMÚN:\n"
            "• VCC (5V) ➔ Positivo común potenciómetros\n"
            "• GND      ➔ Masa / Tierra común sensores y encoders\n"
        )

        if hasattr(self, 'lbl_guia_pinout'):
            self.lbl_guia_pinout.configure(text=texto_armado)

    # =========================================================================
    # PESTAÑA 4: CALIBRACIÓN (Con visualización inmediata de los 6 encoders)
    # =========================================================================
    def construir_pestaña_calibracion(self):
        frame_top = ctk.CTkFrame(self.tab_calibracion)
        frame_top.pack(pady=10, fill="x", padx=10)
        
        self.entry_com = ctk.CTkEntry(frame_top, placeholder_text="Puerto COM", width=110)
        self.entry_com.pack(side="left", padx=10, pady=10)
        self.entry_com.insert(0, "COM12") 
        
        self.btn_conectar = ctk.CTkButton(frame_top, text="Conectar", width=120, command=self.gestionar_conexion)
        self.btn_conectar.pack(side="left", padx=5, pady=10)

        ctk.CTkLabel(frame_top, text="Perfil Calibración:").pack(side="left", padx=(15, 5), pady=10)
        
        lista_perfiles = self.escanear_perfiles_existentes()
        self.combo_perfiles = ctk.CTkComboBox(frame_top, values=lista_perfiles, width=150)
        self.combo_perfiles.pack(side="left", padx=5, pady=10)
        self.combo_perfiles.set("Predeterminado")

        self.btn_cargar_perfil = ctk.CTkButton(frame_top, text="📂 Cargar", fg_color="#1f6aa5", width=85, command=lambda: self.cargar_perfil_json(self.combo_perfiles.get()))
        self.btn_cargar_perfil.pack(side="left", padx=5, pady=10)
        
        self.btn_guardar_perfil = ctk.CTkButton(frame_top, text="💾 Guardar", fg_color="#28a745", hover_color="#218838", width=90, command=self.guardar_perfil_json)
        self.btn_guardar_perfil.pack(side="right", padx=10, pady=10)

        self.grid_container = ctk.CTkScrollableFrame(self.tab_calibracion, label_text="Componentes Detectados (Slid., Botones y los 6 Encoders)")
        self.grid_container.pack(fill="both", expand=True, padx=10, pady=5)

        self.sliders_ui = []
        self.labels_valores = []
        self.combos_modos = []
        self.entries_nombres = []
        
        self.botones_ui = {}     
        self.encoders_ui = {}    

        self.reconstruir_grid_calibracion()

        frame_status_bar = ctk.CTkFrame(self.tab_calibracion, fg_color="transparent")
        frame_status_bar.pack(fill="x", padx=10, pady=5)

        self.label_status_calib = ctk.CTkLabel(frame_status_bar, text="Estado: Desconectado.", text_color="orange")
        self.label_status_calib.pack(side="left", padx=5)

    def reconstruir_grid_calibracion(self):
        if not hasattr(self, 'grid_container'):
            return

        for widget in self.grid_container.winfo_children():
            widget.destroy()

        self.sliders_ui.clear()
        self.labels_valores.clear()
        self.combos_modos.clear()
        self.entries_nombres.clear()
        self.botones_ui.clear()
        self.encoders_ui.clear()

        sliders_detectados = []
        botones_detectados = []
        encoders_detectados = []

        if hasattr(self, 'elementos_circuito_ui'):
            tiene_matriz = any("Matriz" in combo_func.get() for _, chk, combo_func in self.elementos_circuito_ui if chk.get())

            for pin_nombre, chk_var, combo_func in self.elementos_circuito_ui:
                if chk_var.get():
                    func = combo_func.get()
                    if "Slider" in func or "Eje" in func:
                        sliders_detectados.append(func)
                    elif "Botón" in func or "Boton" in func:
                        botones_detectados.append(func)
                    elif "Encoder" in func:
                        # Agrupar por nombre base del encoder (Ej: "Encoder 1", "Encoder 2", etc.)
                        base = func.split(")")[0] + ")" if ")" in func else func.split()[0] + " " + func.split()[1]
                        if base not in encoders_detectados:
                            encoders_detectados.append(base)

            # Si se configuró la matriz 2x3 (Leonardo R3), poblar los 6 pulsadores SW y 6 encoders
            if tiene_matriz:
                for k in range(1, 7):
                    nom_btn = f"Pulsador SW {k} (Enc {k})"
                    if nom_btn not in botones_detectados:
                        botones_detectados.append(nom_btn)
                for k in range(1, 7):
                    nom_enc = f"Encoder {k}"
                    if nom_enc not in encoders_detectados:
                        encoders_detectados.append(nom_enc)

        import re as _re
        def _clave_natural(texto):
            return [int(t) if t.isdigit() else t.lower() for t in _re.split(r'(\d+)', texto)]

        sliders_detectados.sort(key=_clave_natural)
        botones_detectados.sort(key=_clave_natural)
        self.sliders_detectados_orden = list(sliders_detectados)

        # --- SECCIÓN 1: SLIDERS ---
        if sliders_detectados:
            ctk.CTkLabel(self.grid_container, text="🎚️ Sliders y Ejes Analógicos (Inversión Nativa)", font=ctk.CTkFont(size=14, weight="bold"), text_color="#3b8ed0").pack(anchor="w", padx=10, pady=(10, 2))
            
            for idx, nombre_slider in enumerate(sliders_detectados):
                row_frame = ctk.CTkFrame(self.grid_container)
                row_frame.pack(fill="x", pady=3, padx=5)
                
                entry_nom = ctk.CTkEntry(row_frame, width=160, font=ctk.CTkFont(size=12, weight="bold"))
                entry_nom.insert(0, nombre_slider)
                entry_nom.pack(side="left", padx=10, pady=8)
                self.entries_nombres.append(entry_nom)
                
                bar = ctk.CTkProgressBar(row_frame, width=220)
                bar.pack(side="left", padx=15)
                bar.set(0.0)
                self.sliders_ui.append(bar)
                
                lbl_val = ctk.CTkLabel(row_frame, text="Salida: 0.00", font=ctk.CTkFont(size=12, family="Consolas"), width=90, anchor="e")
                lbl_val.pack(side="left", padx=5)
                self.labels_valores.append(lbl_val)

        # --- SECCIÓN 2: BOTONES DIGITALES ---
        if botones_detectados:
            ctk.CTkLabel(self.grid_container, text="🔘 Botones Digitales Activos", font=ctk.CTkFont(size=14, weight="bold"), text_color="#28a745").pack(anchor="w", padx=10, pady=(15, 2))
            
            btn_grid_frame = ctk.CTkFrame(self.grid_container, fg_color="transparent")
            btn_grid_frame.pack(fill="x", padx=10, pady=5)
            
            for i, b_nombre in enumerate(botones_detectados):
                b_frame = ctk.CTkFrame(btn_grid_frame)
                b_frame.pack(side="left", padx=6, pady=5)
                
                ctk.CTkLabel(b_frame, text=b_nombre, font=ctk.CTkFont(size=10, weight="bold")).pack(padx=8, pady=(5, 2))
                
                ind_canvas = ctk.CTkCanvas(b_frame, width=35, height=35, bg="#2b2b2b", highlightthickness=0)
                ind_canvas.pack(pady=(0, 5))
                circulo = ind_canvas.create_oval(5, 5, 30, 30, fill="#333333", outline="#555555", width=2)
                
                self.botones_ui[b_nombre] = {"canvas": ind_canvas, "circulo": circulo}

        # --- SECCIÓN 3: LOS 6 ENCODERS ---
        if encoders_detectados:
            ctk.CTkLabel(self.grid_container, text="🔄 Encoders y Rotativos Activos (6 Unidades)", font=ctk.CTkFont(size=14, weight="bold"), text_color="#f39c12").pack(anchor="w", padx=10, pady=(15, 2))
            
            for enc_nombre in sorted(encoders_detectados):
                enc_frame_container = ctk.CTkFrame(self.grid_container)
                enc_frame_container.pack(fill="x", padx=5, pady=4)
                
                enc_sub = ctk.CTkFrame(enc_frame_container, fg_color="transparent")
                enc_sub.pack(padx=10, pady=6, anchor="w")

                ctk.CTkLabel(enc_sub, text=enc_nombre, font=ctk.CTkFont(size=11, weight="bold"), width=180, anchor="w").pack(side="left", padx=(0, 10))

                enc_canvas = ctk.CTkCanvas(enc_sub, width=70, height=45, bg="#2b2b2b", highlightthickness=0)
                enc_canvas.pack(side="left", padx=(5, 10))

                f_izq = enc_canvas.create_polygon(20, 22, 4, 10, 4, 34, fill="#333333", outline="")
                f_der = enc_canvas.create_polygon(50, 22, 66, 10, 66, 34, fill="#333333", outline="")

                ctrl_enc = ctk.CTkFrame(enc_sub, fg_color="transparent")
                ctrl_enc.pack(side="left", padx=10)

                bar_enc = ctk.CTkProgressBar(ctrl_enc, width=180)
                bar_enc.pack(anchor="w", pady=(0, 2))
                bar_enc.set(0.0)

                mini_bar_sens = ctk.CTkSlider(ctrl_enc, from_=1, to=5, number_of_steps=4, width=180)
                mini_bar_sens.set(1)
                mini_bar_sens.pack(anchor="w", pady=2)

                lbl_enc_val = ctk.CTkLabel(ctrl_enc, text="Valor: 0 / 250", font=ctk.CTkFont(size=10, family="Consolas"), text_color="#3b8ed0")
                lbl_enc_val.pack(anchor="w", pady=(2, 0))

                self.encoders_ui[enc_nombre] = {
                    "canvas": enc_canvas,
                    "flecha_izq": f_izq,
                    "flecha_der": f_der,
                    "barra_senal": bar_enc,
                    "sensibilidad": mini_bar_sens,
                    "label_valor": lbl_enc_val
                }

        if not sliders_detectados and not botones_detectados and not encoders_detectados:
            ctk.CTkLabel(self.grid_container, text="⚠️ No hay componentes activos en 'Diseñar circuito'.", text_color="yellow").pack(pady=30)

    # =========================================================================
    # PESTAÑA 5: VISUALIZADOR
    # =========================================================================
    def construir_pestaña_visualizador(self):
        frame_vis = ctk.CTkFrame(self.tab_visualizador, fg_color="transparent")
        frame_vis.pack(fill="both", expand=True, padx=10, pady=10)

        ctk.CTkLabel(frame_vis, text="👁️ VISUALIZADOR EN TIEMPO REAL DE ENTRADAS Y PINES", font=ctk.CTkFont(size=16, weight="bold"), text_color="#3b8ed0").pack(pady=5)
        ctk.CTkLabel(frame_vis, text="Monitor directo del hardware activo", font=ctk.CTkFont(size=12), text_color="gray").pack(pady=(0, 10))

        self.scroll_visualizador = ctk.CTkScrollableFrame(frame_vis, label_text="Estado de Entradas Físicas Detectadas")
        self.scroll_visualizador.pack(fill="both", expand=True, padx=5, pady=5)

        self.actualizar_texto_visualizador()

    def actualizar_texto_visualizador(self):
        if not hasattr(self, 'scroll_visualizador'):
            return

        for widget in self.scroll_visualizador.winfo_children():
            widget.destroy()

        if not hasattr(self, 'elementos_circuito_ui'):
            return

        self.vis_labels = {}
        for pin_nombre, chk_var, combo_func in self.elementos_circuito_ui:
            if chk_var.get():
                func = combo_func.get()
                if func != "Libre":
                    row = ctk.CTkFrame(self.scroll_visualizador)
                    row.pack(fill="x", pady=4, padx=5)

                    ctk.CTkLabel(row, text=f"Pin: {pin_nombre}", font=ctk.CTkFont(size=12, weight="bold"), width=160, anchor="w").pack(side="left", padx=10, pady=8)
                    ctk.CTkLabel(row, text=f"Función: {func}", font=ctk.CTkFont(size=12), width=300, anchor="w").pack(side="left", padx=10)
                    
                    lbl_estado_val = ctk.CTkLabel(row, text="Valor: --", font=ctk.CTkFont(size=12, family="Consolas", weight="bold"), text_color="#28a745", width=160, anchor="e")
                    lbl_estado_val.pack(side="right", padx=15)
                    
                    self.vis_labels[func] = lbl_estado_val

    def escanear_perfiles_existentes(self):
        perfiles = ["Predeterminado"]
        try:
            if os.path.exists(self.carpeta_perfiles):
                for archivo in os.listdir(self.carpeta_perfiles):
                    if archivo.startswith("perfil_") and archivo.endswith(".json"):
                        nombre_limpio = archivo.replace("perfil_", "").replace(".json", "")
                        if nombre_limpio not in perfiles:
                            perfiles.append(nombre_limpio)
        except:
            pass
        return perfiles

    def guardar_perfil_json(self):
        nombre = self.combo_perfiles.get().strip()
        if not nombre:
            nombre = "Predeterminado"
        
        config_a_guardar = {}
        for idx, entry in enumerate(self.entries_nombres):
            config_a_guardar[f"Slider_{idx+1}"] = {"nombre": entry.get()}

        filename = os.path.join(self.carpeta_perfiles, f"perfil_{nombre}.json")
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(config_a_guardar, f, indent=4)
        except:
            pass

    def cargar_perfil_json(self, nombre):
        filename = os.path.join(self.carpeta_perfiles, f"perfil_{nombre}.json")
        if os.path.exists(filename):
            try:
                with open(filename, 'r', encoding='utf-8') as f:
                    datos = json.load(f)
                for idx, entry in enumerate(self.entries_nombres):
                    key = f"Slider_{idx+1}"
                    if key in datos:
                        entry.delete(0, 'end')
                        entry.insert(0, datos[key].get("nombre", ""))
            except:
                pass

    def gestionar_conexion(self):
        if self.arduino and self.arduino.is_open:
            self.desconectar_hardware()
        else:
            puerto = self.entry_com.get().strip()
            self.btn_conectar.configure(state="disabled", text="Buscando...")
            threading.Thread(target=self.intentar_conexion_asincrona, args=(puerto,), daemon=True).start()

    def intentar_conexion_asincrona(self, puerto):
        try:
            self.arduino = serial.Serial(puerto, 115200, timeout=0.1)
            time.sleep(1.0)
            self.arduino.reset_input_buffer()
            self.after(0, self._notificar_conexion_exitosa, puerto)
        except Exception:
            self.arduino = None
            self.after(0, self._notificar_conexion_fallida, puerto)

    def _notificar_conexion_exitosa(self, puerto):
        self.btn_conectar.configure(state="normal", text="Desconectar", fg_color="red")
        if hasattr(self, 'label_status_calib'):
            self.label_status_calib.configure(text=f"Conectado a {puerto}.", text_color="green")

    def _notificar_conexion_fallida(self, puerto):
        self.btn_conectar.configure(state="normal", text="Conectar", fg_color=["#3B8ED0", "#1F6AA5"])
        if hasattr(self, 'label_status_calib'):
            self.label_status_calib.configure(text=f"Error abriendo {puerto}.", text_color="red")

    def desconectar_hardware(self):
        if self.arduino:
            try:
                if self.arduino.is_open:
                    self.arduino.close()
            except Exception:
                pass
        self.arduino = None
        self.after(0, self._ui_desconectado)

    def _ui_desconectado(self):
        if hasattr(self, 'label_status_calib'):
            self.label_status_calib.configure(text="Estado: Desconectado.", text_color="orange")
        if hasattr(self, 'btn_conectar'):
            self.btn_conectar.configure(text="Conectar", fg_color=["#3B8ED0", "#1F6AA5"])

    def bucle_recepcion_datos(self):
        while self.ejecutando:
            if self.arduino and self.arduino.is_open:
                try:
                    if self.arduino.in_waiting > 300:
                        self.arduino.reset_input_buffer()
                    if self.arduino.in_waiting > 0:
                        linea = self.arduino.readline().decode('utf-8', errors='ignore').strip()
                        if linea.startswith("DATA:") and hasattr(self, 'sliders_ui'):
                            valores = linea.replace("DATA:", "").split(",")
                            # Admite 8 valores (sliders + botones) o 12 (con encoders)
                            if len(valores) >= 8:
                                self.after(0, self.actualizar_interfaz_telemetria, valores)
                except Exception:
                    pass
            time.sleep(0.005)

    def actualizar_interfaz_telemetria(self, valores):
        try:
            # 1. Sliders / Ejes Analógicos
            slider_keys = getattr(self, 'sliders_detectados_orden', [
                "Eje 1 (A0)", "Eje 2 (A1)", "Eje 3 (A2)", "Eje 4 (A3)"
            ])
            num_sliders = len(self.sliders_ui)
            for idx in range(num_sliders):
                if idx < len(valores):
                    v_crudo = int(valores[idx])
                    val_cal = max(0.0, min(1.0, 1.0 - (v_crudo / 1023.0)))
                    self.sliders_ui[idx].set(val_cal)
                    if idx < len(self.labels_valores):
                        self.labels_valores[idx].configure(text=f"Salida: {val_cal:.2f}")

                    if idx < len(slider_keys):
                        sk = slider_keys[idx]
                        if hasattr(self, 'vis_labels') and sk in self.vis_labels:
                            self.vis_labels[sk].configure(text=f"Valor: {val_cal:.2f}")

            # 2. Botones Digitales y 3. Encoders Rotativos
            if len(valores) >= 16:
                # Formato dinámico / Leonardo R3: [sliders..., botones..., enc1..enc6]
                offset_enc = len(valores) - 6
                for i, (b_nombre, b_dict) in enumerate(self.botones_ui.items()):
                    idx_val = num_sliders + i
                    if idx_val < offset_enc:
                        b_val = int(valores[idx_val])
                        color_fill = "#28a745" if b_val == 1 else "#333333"
                        b_dict["canvas"].itemconfig(b_dict["circulo"], fill=color_fill)
                        if hasattr(self, 'vis_labels') and b_nombre in self.vis_labels:
                            self.vis_labels[b_nombre].configure(text=f"Estado: {'Activado' if b_val == 1 else 'Reposo'}")

                for i, (enc_nombre, dict_enc) in enumerate(self.encoders_ui.items()):
                    idx_val = offset_enc + i
                    if idx_val < len(valores):
                        val_enc = int(valores[idx_val])
                        dict_enc["barra_senal"].set(max(0.0, min(1.0, val_enc / 250.0)))
                        dict_enc["label_valor"].configure(text=f"Valor: {val_enc} / 250")

                        prev_val = self._ultimos_enc_valores.get(enc_nombre, val_enc)
                        if val_enc > prev_val:
                            dict_enc["canvas"].itemconfig(dict_enc["flecha_der"], fill="#28a745")
                            self.after(120, lambda c=dict_enc["canvas"], f=dict_enc["flecha_der"]: c.itemconfig(f, fill="#333333"))
                        elif val_enc < prev_val:
                            dict_enc["canvas"].itemconfig(dict_enc["flecha_izq"], fill="#28a745")
                            self.after(120, lambda c=dict_enc["canvas"], f=dict_enc["flecha_izq"]: c.itemconfig(f, fill="#333333"))
                        self._ultimos_enc_valores[enc_nombre] = val_enc
            else:
                botones_orden = [
                    "Encoder 2 (Completo) Botón",
                    "Encoder 3 (Solo Botón)",
                    "Encoder 4 (Solo Botón)",
                    "Encoder 5 (Completo) Botón"
                ]
                for i, (b_nombre, b_dict) in enumerate(self.botones_ui.items()):
                    if b_nombre in botones_orden:
                        idx_val = 4 + botones_orden.index(b_nombre)
                    else:
                        idx_val = 4 + i
                    if idx_val < len(valores):
                        b_val = int(valores[idx_val])
                        color_fill = "#28a745" if b_val == 1 else "#333333"
                        b_dict["canvas"].itemconfig(b_dict["circulo"], fill=color_fill)
                        if hasattr(self, 'vis_labels') and b_nombre in self.vis_labels:
                            self.vis_labels[b_nombre].configure(text=f"Estado: {'Activado' if b_val == 1 else 'Reposo'}")

                if len(valores) >= 12:
                    enc_orden = [
                        "Encoder 1 (Solo Rotor)",
                        "Encoder 2 (Completo)",
                        "Encoder 5 (Completo)",
                        "Encoder 6 (Solo Rotor)"
                    ]
                    for i, enc_nombre in enumerate(enc_orden):
                        idx_val = 8 + i
                        if enc_nombre in self.encoders_ui and idx_val < len(valores):
                            val_enc = int(valores[idx_val])
                            dict_enc = self.encoders_ui[enc_nombre]
                            dict_enc["barra_senal"].set(max(0.0, min(1.0, val_enc / 250.0)))
                            dict_enc["label_valor"].configure(text=f"Valor: {val_enc} / 250")

                            prev_val = self._ultimos_enc_valores.get(enc_nombre, val_enc)
                            if val_enc > prev_val:
                                dict_enc["canvas"].itemconfig(dict_enc["flecha_der"], fill="#28a745")
                                self.after(120, lambda c=dict_enc["canvas"], f=dict_enc["flecha_der"]: c.itemconfig(f, fill="#333333"))
                            elif val_enc < prev_val:
                                dict_enc["canvas"].itemconfig(dict_enc["flecha_izq"], fill="#28a745")
                                self.after(120, lambda c=dict_enc["canvas"], f=dict_enc["flecha_izq"]: c.itemconfig(f, fill="#333333"))
                            self._ultimos_enc_valores[enc_nombre] = val_enc
        except Exception:
            pass

    def _maximizar_ventana(self):
        try:
            self.state("zoomed")
        except Exception:
            pass

    def alternar_pantalla_completa(self, event=None):
        try:
            es_fullscreen = bool(self.attributes("-fullscreen"))
            self.attributes("-fullscreen", not es_fullscreen)
        except Exception:
            pass

    def salir_pantalla_completa(self, event=None):
        try:
            self.attributes("-fullscreen", False)
        except Exception:
            pass

    def al_cerrar(self):
        self.ejecutando = False
        self.desconectar_hardware()
        self.destroy()

if __name__ == "__main__":
    app = EcosistemaButtonBoxAvanzado()
    app.mainloop()
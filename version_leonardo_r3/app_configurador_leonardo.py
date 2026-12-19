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
            {"pin": "Pin A0", "activo": True, "funcion": "Slider 2 (Eje Y)"},
            {"pin": "Pin A1", "activo": True, "funcion": "Slider 1 (Eje X)"},
            {"pin": "Pin A2", "activo": True, "funcion": "Slider 3 (Rx)"},
            {"pin": "Pin A3", "activo": True, "funcion": "Slider 4 (Ry)"},
            {"pin": "Pin A4", "activo": False, "funcion": "Libre"},
            {"pin": "Pin A5", "activo": False, "funcion": "Libre"},
            {"pin": "Pin 0 (RX)", "activo": False, "funcion": "Libre"},
            {"pin": "Pin 1 (TX)", "activo": False, "funcion": "Libre"},
            {"pin": "Pin 2 (SDA / INT1)", "activo": True, "funcion": "Encoder 1 (Solo Rotor) A"},
            {"pin": "Pin 3 (SCL / INT0)", "activo": True, "funcion": "Encoder 1 (Solo Rotor) B"},
            {"pin": "Pin 4", "activo": True, "funcion": "Encoder 2 (Completo) Botón"},
            {"pin": "Pin 5 (PWM)", "activo": True, "funcion": "Encoder 2 (Completo) A"},
            {"pin": "Pin 6 (PWM)", "activo": True, "funcion": "Encoder 2 (Completo) B"},
            {"pin": "Pin 7 (INT4)", "activo": True, "funcion": "Encoder 3 (Solo Botón)"},
            {"pin": "Pin 8", "activo": True, "funcion": "Encoder 4 (Solo Botón)"},
            {"pin": "Pin 9 (PWM)", "activo": True, "funcion": "Encoder 5 (Completo) Botón"},
            {"pin": "Pin 10 (PWM)", "activo": True, "funcion": "Encoder 5 (Completo) A"},
            {"pin": "Pin 11 (PWM)", "activo": False, "funcion": "Libre"},
            {"pin": "Pin 12", "activo": False, "funcion": "Libre"},
            {"pin": "Pin 13 (LED)", "activo": False, "funcion": "Libre"},
            {"pin": "Pin 14 (MISO ICSP)", "activo": True, "funcion": "Encoder 5 (Completo) B"},
            {"pin": "Pin 15 (SCK ICSP)", "activo": True, "funcion": "Encoder 6 (Solo Rotor) A"},
            {"pin": "Pin 16 (MOSI ICSP)", "activo": True, "funcion": "Encoder 6 (Solo Rotor) B"},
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
            "Libre", "Slider 1 (Eje X)", "Slider 2 (Eje Y)", "Slider 3 (Rx)", "Slider 4 (Ry)",
            "Encoder 1 A", "Encoder 1 B",
            "Encoder 2 A", "Encoder 2 B", "Encoder 2 (Completo) Botón",
            "Encoder 3 A", "Encoder 3 B", "Encoder 3 (Solo Botón)",
            "Encoder 4 A", "Encoder 4 B", "Encoder 4 (Solo Botón)",
            "Encoder 5 A", "Encoder 5 B", "Encoder 5 (Completo) Botón",
            "Encoder 6 A", "Encoder 6 B",
            "Encoder 1 (Solo Rotor) A", "Encoder 1 (Solo Rotor) B",
            "Encoder 2 (Completo) A", "Encoder 2 (Completo) B",
            "Encoder 5 (Completo) A", "Encoder 5 (Completo) B",
            "Encoder 6 (Solo Rotor) A", "Encoder 6 (Solo Rotor) B",
            "Matriz Fila 0 (SW1, SW2, SW3)", "Matriz Fila 1 (SW4, SW5, SW6)",
            "Matriz Columna 0 (SW1, SW4)", "Matriz Columna 1 (SW2, SW5)", "Matriz Columna 2 (SW3, SW6)",
            "LED Indicador"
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
                self.seg_placa_pinout.set("Arduino Pro Micro")
                self.cambiar_imagen_pinout("Arduino Pro Micro")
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

        # Mapeo por defecto según el preset base (4 Sliders y 6 Encoders)
        pines_map = {
            "s1": "A1",
            "s2": "A0",
            "s3": "A2",
            "s4": "A3",
            "enc2_btn": "4",
            "enc3_btn": "7",
            "enc4_btn": "8",
            "enc5_btn": "9",
            "enc1_a": "2",
            "enc1_b": "3",
            "enc2_a": "5",
            "enc2_b": "6",
            "enc5_a": "10",
            "enc5_b": "14",
            "enc6_a": "15",
            "enc6_b": "16",
        }

        import re
        def parsear_pin(pin_texto):
            if "A0" in pin_texto: return "A0"
            if "A1" in pin_texto: return "A1"
            if "A2" in pin_texto: return "A2"
            if "A3" in pin_texto: return "A3"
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

        if hasattr(self, 'elementos_circuito_ui') and self.elementos_circuito_ui:
            for pin_nombre, chk_var, combo_func in self.elementos_circuito_ui:
                activo = chk_var.get()
                func = combo_func.get()
                pin_num = parsear_pin(pin_nombre) if activo and func != "Libre" else "-1"

                if "Slider 1" in func: pines_map["s1"] = pin_num
                elif "Slider 2" in func: pines_map["s2"] = pin_num
                elif "Slider 3" in func: pines_map["s3"] = pin_num
                elif "Slider 4" in func: pines_map["s4"] = pin_num
                elif "Encoder 2" in func and "Botón" in func: pines_map["enc2_btn"] = pin_num
                elif "Encoder 3" in func and "Botón" in func: pines_map["enc3_btn"] = pin_num
                elif "Encoder 4" in func and "Botón" in func: pines_map["enc4_btn"] = pin_num
                elif "Encoder 5" in func and "Botón" in func: pines_map["enc5_btn"] = pin_num
                elif "Encoder 1" in func and "A" in func: pines_map["enc1_a"] = pin_num
                elif "Encoder 1" in func and "B" in func: pines_map["enc1_b"] = pin_num
                elif "Encoder 2" in func and "A" in func: pines_map["enc2_a"] = pin_num
                elif "Encoder 2" in func and "B" in func: pines_map["enc2_b"] = pin_num
                elif "Encoder 5" in func and "A" in func: pines_map["enc5_a"] = pin_num
                elif "Encoder 5" in func and "B" in func: pines_map["enc5_b"] = pin_num
                elif "Encoder 6" in func and "A" in func: pines_map["enc6_a"] = pin_num
                elif "Encoder 6" in func and "B" in func: pines_map["enc6_b"] = pin_num

        codigo_ino = f"""/* 
  Firmware optimizado: 4 Sliders (0-1023) + 4 Botones + 4 Encoders Rotativos
  Generado automáticamente por Ecosistema Button Box
*/
#include <Joystick.h>

Joystick_ Joystick(JOYSTICK_DEFAULT_REPORT_ID, JOYSTICK_TYPE_JOYSTICK,
  32, 0,                  // 32 botones, 0 hat switches
  true, true, true,       // X, Y, Z habilitados
  true, true, true);      // Rx, Ry, Rz habilitados

// Pines Analógicos (Sliders)
const int pinSlider1 = {pines_map['s1']};
const int pinSlider2 = {pines_map['s2']};
const int pinSlider3 = {pines_map['s3']};
const int pinSlider4 = {pines_map['s4']};

// Pines Botones Digitales
const int pinEnc2Btn = {pines_map['enc2_btn']};
const int pinEnc3Btn = {pines_map['enc3_btn']};
const int pinEnc4Btn = {pines_map['enc4_btn']};
const int pinEnc5Btn = {pines_map['enc5_btn']};

// Pines Encoders Rotativos (Canales A y B)
const int pinEnc1A = {pines_map['enc1_a']};
const int pinEnc1B = {pines_map['enc1_b']};
const int pinEnc2A = {pines_map['enc2_a']};
const int pinEnc2B = {pines_map['enc2_b']};
const int pinEnc5A = {pines_map['enc5_a']};
const int pinEnc5B = {pines_map['enc5_b']};
const int pinEnc6A = {pines_map['enc6_a']};
const int pinEnc6B = {pines_map['enc6_b']};

int lastState1 = 0, lastState2 = 0, lastState5 = 0, lastState6 = 0;
int encPos1 = 125, encPos2 = 125, encPos5 = 125, encPos6 = 125;
unsigned long lastSerialTime = 0;

void setup() {{
  Serial.begin(115200);
  Joystick.begin();

  Joystick.setXAxisRange(0, 1023);
  Joystick.setYAxisRange(0, 1023);
  Joystick.setRxAxisRange(0, 1023);
  Joystick.setRyAxisRange(0, 1023);

  // Configuración de Botones con resistencia PULLUP interna
  if (pinEnc2Btn >= 0) pinMode(pinEnc2Btn, INPUT_PULLUP);
  if (pinEnc3Btn >= 0) pinMode(pinEnc3Btn, INPUT_PULLUP);
  if (pinEnc4Btn >= 0) pinMode(pinEnc4Btn, INPUT_PULLUP);
  if (pinEnc5Btn >= 0) pinMode(pinEnc5Btn, INPUT_PULLUP);

  // Configuración de Encoders Rotativos
  if (pinEnc1A >= 0 && pinEnc1B >= 0) {{
    pinMode(pinEnc1A, INPUT_PULLUP); pinMode(pinEnc1B, INPUT_PULLUP);
    lastState1 = (digitalRead(pinEnc1A) << 1) | digitalRead(pinEnc1B);
  }}
  if (pinEnc2A >= 0 && pinEnc2B >= 0) {{
    pinMode(pinEnc2A, INPUT_PULLUP); pinMode(pinEnc2B, INPUT_PULLUP);
    lastState2 = (digitalRead(pinEnc2A) << 1) | digitalRead(pinEnc2B);
  }}
  if (pinEnc5A >= 0 && pinEnc5B >= 0) {{
    pinMode(pinEnc5A, INPUT_PULLUP); pinMode(pinEnc5B, INPUT_PULLUP);
    lastState5 = (digitalRead(pinEnc5A) << 1) | digitalRead(pinEnc5B);
  }}
  if (pinEnc6A >= 0 && pinEnc6B >= 0) {{
    pinMode(pinEnc6A, INPUT_PULLUP); pinMode(pinEnc6B, INPUT_PULLUP);
    lastState6 = (digitalRead(pinEnc6A) << 1) | digitalRead(pinEnc6B);
  }}
}}

void procesarEncoder(int pinA, int pinB, int &lastState, int &pos, int btnCW, int btnCCW) {{
  if (pinA < 0 || pinB < 0) return;
  int a = digitalRead(pinA);
  int b = digitalRead(pinB);
  int state = (a << 1) | b;
  if (state != lastState) {{
    int sum = (lastState << 2) | state;
    if (sum == 0b1101 || sum == 0b0100 || sum == 0b0010 || sum == 0b1011) {{
      if (pos < 250) pos += 2;
      if (btnCW >= 0) {{
        Joystick.setButton(btnCW, 1);
        delayMicroseconds(60);
        Joystick.setButton(btnCW, 0);
      }}
    }} else if (sum == 0b1110 || sum == 0b0111 || sum == 0b0001 || sum == 0b1000) {{
      if (pos > 0) pos -= 2;
      if (btnCCW >= 0) {{
        Joystick.setButton(btnCCW, 1);
        delayMicroseconds(60);
        Joystick.setButton(btnCCW, 0);
      }}
    }}
    lastState = state;
  }}
}}

void loop() {{
  // 1. Lectura de Sliders Analógicos
  int s1 = (pinSlider1 >= 0) ? analogRead(pinSlider1) : 0;
  int s2 = (pinSlider2 >= 0) ? analogRead(pinSlider2) : 0;
  int s3 = (pinSlider3 >= 0) ? analogRead(pinSlider3) : 0;
  int s4 = (pinSlider4 >= 0) ? analogRead(pinSlider4) : 0;

  Joystick.setXAxis(s1);
  Joystick.setYAxis(s2);
  Joystick.setRxAxis(s3);
  Joystick.setRyAxis(s4);

  // 2. Lectura de Botones Digitales (PULLUP -> Activo en LOW)
  int b2 = (pinEnc2Btn >= 0) ? !digitalRead(pinEnc2Btn) : 0;
  int b3 = (pinEnc3Btn >= 0) ? !digitalRead(pinEnc3Btn) : 0;
  int b4 = (pinEnc4Btn >= 0) ? !digitalRead(pinEnc4Btn) : 0;
  int b5 = (pinEnc5Btn >= 0) ? !digitalRead(pinEnc5Btn) : 0;

  Joystick.setButton(0, b2);
  Joystick.setButton(1, b3);
  Joystick.setButton(2, b4);
  Joystick.setButton(3, b5);

  // 3. Lectura de Encoders Rotativos (Botones virtuales 4..11 para giro horario/antihorario)
  procesarEncoder(pinEnc1A, pinEnc1B, lastState1, encPos1, 4, 5);
  procesarEncoder(pinEnc2A, pinEnc2B, lastState2, encPos2, 6, 7);
  procesarEncoder(pinEnc5A, pinEnc5B, lastState5, encPos5, 8, 9);
  procesarEncoder(pinEnc6A, pinEnc6B, lastState6, encPos6, 10, 11);

  // 4. Telemetría Serie a frecuencia controlada (~40 Hz, cada 25 ms)
  unsigned long now = millis();
  if (now - lastSerialTime >= 25) {{
    lastSerialTime = now;
    Serial.print("DATA:");
    Serial.print(s1); Serial.print(",");
    Serial.print(s2); Serial.print(",");
    Serial.print(s3); Serial.print(",");
    Serial.print(s4); Serial.print(",");
    Serial.print(b2); Serial.print(",");
    Serial.print(b3); Serial.print(",");
    Serial.print(b4); Serial.print(",");
    Serial.print(b5); Serial.print(",");
    Serial.print(encPos1); Serial.print(",");
    Serial.print(encPos2); Serial.print(",");
    Serial.print(encPos5); Serial.print(",");
    Serial.println(encPos6);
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
                    if "Slider" in func:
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
                    if "Slider" in func:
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

        sliders_detectados.sort()
        botones_detectados.sort()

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
            # 1. Sliders Analógicos (4 canales)
            slider_keys = [
                "Slider 1 (Eje X)",
                "Slider 2 (Eje Y)",
                "Slider 3 (Rx)",
                "Slider 4 (Ry)"
            ]
            for idx in range(min(len(slider_keys), len(self.sliders_ui))):
                if idx < len(valores):
                    v_crudo = int(valores[idx])
                    val_cal = max(0.0, min(1.0, 1.0 - (v_crudo / 1023.0)))
                    self.sliders_ui[idx].set(val_cal)
                    if idx < len(self.labels_valores):
                        self.labels_valores[idx].configure(text=f"Salida: {val_cal:.2f}")

                    sk = slider_keys[idx]
                    if hasattr(self, 'vis_labels') and sk in self.vis_labels:
                        self.vis_labels[sk].configure(text=f"Valor: {val_cal:.2f}")

            # 2. Botones Digitales
            # Si len(valores) >= 16: Formato Leonardo R3 (6 pulsadores de matriz SW1..SW6 en índices 4..9)
            # Si len(valores) < 16: Formato Pro Micro (4 botones en índices 4..7)
            if len(valores) >= 16:
                for i, (b_nombre, b_dict) in enumerate(self.botones_ui.items()):
                    idx_val = 4 + i
                    if idx_val < 10 and idx_val < len(valores):
                        b_val = int(valores[idx_val])
                        color_fill = "#28a745" if b_val == 1 else "#333333"
                        b_dict["canvas"].itemconfig(b_dict["circulo"], fill=color_fill)
                        if hasattr(self, 'vis_labels') and b_nombre in self.vis_labels:
                            self.vis_labels[b_nombre].configure(text=f"Estado: {'Activado' if b_val == 1 else 'Reposo'}")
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

            # 3. Encoders Rotativos
            # Formato Leonardo R3 (16 valores): 6 encoders en índices 10..15
            # Formato Pro Micro (12 valores): 4 encoders en índices 8..11
            if len(valores) >= 16:
                for i, (enc_nombre, dict_enc) in enumerate(self.encoders_ui.items()):
                    idx_val = 10 + i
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
            elif len(valores) >= 12:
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
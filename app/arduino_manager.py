"""Gestión unificada de puertos serie, sketches de firmware, arduino-cli y librerías."""

import json
import os
import re
import shutil
import subprocess
import urllib.request
import zipfile
from typing import Callable

import serial.tools.list_ports

from app.paths import get_arduino_cli_path, get_data_dir, get_resource_path

BOARD_TARGETS = {
    "Arduino Leonardo R3 (ATmega32U4)": "arduino:avr:leonardo",
    "Arduino Pro Micro (5V 16MHz / Leonardo)": "arduino:avr:leonardo",
    "Arduino Uno": "arduino:avr:uno",
    "Arduino Mega 2560": "arduino:avr:mega",
    "ESP32-WROOM-32D (Dev Module)": "esp32:esp32:esp32",
    "ESP32-S3 DevKitC-1 (USB HID + TFT)": "esp32:esp32:esp32s3:USBMode=default,CDCOnBoot=default,UploadMode=cdc",
    "ESP32-S3 SuperMini (USB HID + TFT)": "esp32:esp32:esp32s3:USBMode=default,CDCOnBoot=default,UploadMode=cdc",
}

FIRMWARE_PRESETS = {
    "Button Box — Dinámico (según 'Diseñar circuito')": {
        "mode": "dynamic_buttonbox",
        "default_board": "Arduino Leonardo R3 (ATmega32U4)",
        "desc": "Genera automáticamente el código HID Joystick + telemetría serie según tu mapa de pines.",
    },
    "Button Box — 11 Botones + LEDs WS2812": {
        "mode": "file",
        "path": ("firmware_presets", "firmware_11btn_ws2812.ino"),
        "default_board": "Arduino Leonardo R3 (ATmega32U4)",
        "desc": "11 interruptores HID (pines 2-7 y 9-13) + 11 LEDs WS2812 en pin 8 configurables por telemetría (B1..B11).",
    },
    "Telemetría SP2 — NethTelemetry (LEDs, Servo, Motor, TM1637)": {
        "mode": "file",
        "path": ("sketches_telemetria", "NethTelemetry", "NethTelemetry.ino"),
        "default_board": "Arduino Pro Micro (5V 16MHz / Leonardo)",
        "desc": "Firmware principal de telemetría con pines configurables desde la pestaña Telemetría.",
    },
    "Telemetría SP2 — Pantalla TFT Redonda 1.28\" (GC9A01)": {
        "mode": "file",
        "path": ("sketches_telemetria", "TFT_Redonda_128", "TFT_Redonda_128.ino"),
        "default_board": "Arduino Pro Micro (5V 16MHz / Leonardo)",
        "desc": "Indicador circular en pantalla GC9A01A por SPI (canal T1).",
    },
    "Telemetría SP2 — Mapa Navegación TFT (ESP32-WROOM-32D + GC9A01)": {
        "mode": "file",
        "path": ("sketches_telemetria", "TFT_ESP32_Mapa", "TFT_ESP32_Mapa.ino"),
        "default_board": "ESP32-WROOM-32D (Dev Module)",
        "desc": "Mapa del juego en tiempo real en Flash + HUD sobre GC9A01A (pines FR-SGP VSPI).",
    },
    "Telemetría SP2 — Botonera Bidireccional Serial (4 Botones + 4 LEDs)": {
        "mode": "file",
        "path": ("sketches_telemetria", "Botonera_Ejemplo", "Botonera_Ejemplo.ino"),
        "default_board": "Arduino Pro Micro (5V 16MHz / Leonardo)",
        "desc": "Envía BTN:1..4 al PC y enciende LEDs B1..B4 según el estado real del avión.",
    },
}

REQUIRED_MANAGER_LIBS = [
    "Adafruit NeoPixel",
    "Servo",
    "Adafruit GFX Library",
    "Adafruit GC9A01A",
]

JOYSTICK_ZIP_URL = "https://github.com/MHeironimus/ArduinoJoystickLibrary/archive/refs/heads/master.zip"


def list_serial_ports_detailed() -> list[dict]:
    """Devuelve lista de puertos COM detectados ordenados con USB primero."""
    result = []
    for p in serial.tools.list_ports.comports():
        desc = p.description or p.device
        if p.device not in desc:
            label = f"{p.device} — {desc}"
        else:
            label = desc
        result.append({
            "device": p.device,
            "description": desc,
            "hwid": p.hwid or "",
            "label": label,
        })
    result.sort(key=lambda item: (item["device"] == "COM1", item["device"]))
    return result


def extract_com_port(text: str) -> str:
    """Extrae 'COMx' de una cadena tipo 'COM12 — Arduino Leonardo' o 'COM12'."""
    if not text:
        return ""
    m = re.search(r"(COM\d+)", text.strip(), re.IGNORECASE)
    return m.group(1).upper() if m else text.strip()


def detect_board_name_from_port(port: str) -> str | None:
    """Detecta automáticamente el modelo de placa a partir del VID/PID USB del puerto COM."""
    dev = extract_com_port(port)
    if not dev:
        return None
    for p in serial.tools.list_ports.comports():
        if (p.device or "").upper() != dev:
            continue
        vid = getattr(p, "vid", None)
        pid = getattr(p, "pid", None)
        desc = (p.description or "").upper()
        if vid == 0x303A:
            return "ESP32-S3 SuperMini (USB HID + TFT)"
        if vid == 0x2341 and pid in (0x8036, 0x0036):
            return "Arduino Leonardo R3 (ATmega32U4)"
        if vid == 0x1B4F:
            return "Arduino Pro Micro (5V 16MHz / Leonardo)"
        if vid == 0x2341 and pid in (0x0043, 0x0001):
            return "Arduino Uno"
        if vid == 0x2341 and pid in (0x0042, 0x0010):
            return "Arduino Mega 2560"
        if "CP210" in desc:
            return "ESP32-WROOM-32D (Dev Module)"
    return None


def get_board_preset_description(board_label: str) -> str:
    """Descripción clara del preset universal que se instala automáticamente según la placa."""
    fqbn = BOARD_TARGETS.get(board_label, "arduino:avr:leonardo")
    if "esp32s3" in fqbn:
        return (
            "Preset Universal ESP32-S3 SuperMini: Mando USB HID (Gamepad 32 botones) + Pantalla GC9A01 "
            "(Mapa, Giroscopio, Radar A-A/A-G, Reloj, Pista y Cámara Jugador en pines 12,11,10,9,8,7) + "
            "Servos S1..S4 + Tira WS2812 + LEDs + Botones (Pulso/Toggle/Sincro) y Panel de luces."
        )
    if fqbn.startswith("esp32:"):
        return (
            "Preset Universal ESP32-WROOM-32D: incluye Pantalla GC9A01 (Mapa, Giroscopio, Radar A-A/A-G, Reloj, Pista y Cámara Jugador "
            "en pines 18,23,5,16,17,4) + Servos S1..S4 + Tira WS2812 + LEDs + Botones (Pulso/Toggle/Sincro) en Multi Controlador."
        )
    if fqbn == "arduino:avr:leonardo":
        return (
            "Preset Universal ATmega32U4 (HID + Telemetría): botones/ejes como Joystick USB + WS2812 (L1..L4, B1..B16), "
            "Servos S1..S4, PWM, TM1637 y Botones Pulso/Toggle/Sincro en vivo desde Multi Controlador."
        )
    return (
        "Preset Universal AVR (Telemetría + Botonera Serie): WS2812 (L1..L4, B1..B16), Servos S1..S4, PWM, TM1637 "
        "y Botones BTN:x (Pulso/Toggle/Sincro) configurables en vivo desde Multi Controlador."
    )


def _creation_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def get_bundled_libs_dir() -> str:
    return os.path.join(get_data_dir(), "arduino_libraries")


def _find_joystick_header() -> bool:
    candidates = [
        os.path.join(get_bundled_libs_dir(), "Joystick", "src", "Joystick.h"),
        os.path.join(get_bundled_libs_dir(), "Joystick", "Joystick.h"),
        os.path.join(get_resource_path("arduino_libraries"), "Joystick", "src", "Joystick.h"),
        os.path.join(os.path.expanduser("~"), "Documents", "Arduino", "libraries", "Joystick", "src", "Joystick.h"),
        os.path.join(os.path.expanduser("~"), "Documents", "Arduino", "libraries", "ArduinoJoystickLibrary-master", "src", "Joystick.h"),
        os.path.join(os.path.expanduser("~"), "OneDrive", "Documents", "Arduino", "libraries", "Joystick", "src", "Joystick.h"),
    ]
    return any(os.path.isfile(p) for p in candidates)


def check_arduino_environment() -> dict:
    """Comprueba el estado de arduino-cli, core arduino:avr y librerías clave."""
    cli = get_arduino_cli_path()
    cli_ok = (cli == "arduino-cli" and shutil.which("arduino-cli") is not None) or os.path.isfile(cli)
    if not cli_ok:
        return {
            "cli_ok": False,
            "avr_ok": False,
            "libs_missing": list(REQUIRED_MANAGER_LIBS) + ["Joystick"],
            "ready": False,
            "cli_path": cli,
        }

    avr_ok = False
    esp32_ok = False
    installed_libs: set[str] = set()

    try:
        res_core = subprocess.run(
            [cli, "core", "list", "--format", "json"],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=_creation_flags(),
        )
        if res_core.returncode == 0 and res_core.stdout.strip():
            data = json.loads(res_core.stdout)
            platforms = data.get("platforms", []) if isinstance(data, dict) else data
            for p in platforms or []:
                pid = p.get("id", "")
                if pid == "arduino:avr":
                    avr_ok = True
                elif pid == "esp32:esp32":
                    esp32_ok = True
    except Exception:
        pass

    try:
        res_lib = subprocess.run(
            [cli, "lib", "list", "--format", "json"],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=_creation_flags(),
        )
        if res_lib.returncode == 0 and res_lib.stdout.strip():
            data = json.loads(res_lib.stdout)
            libs = data.get("installed_libraries", []) if isinstance(data, dict) else data
            for item in libs or []:
                lib_info = item.get("library", item)
                name = lib_info.get("name", "")
                if name:
                    installed_libs.add(name.lower())
    except Exception:
        pass

    bundled_dir = get_bundled_libs_dir()
    if os.path.isdir(bundled_dir):
        for entry in os.listdir(bundled_dir):
            installed_libs.add(entry.lower().replace("_", " "))

    missing = []
    for req in REQUIRED_MANAGER_LIBS:
        req_l = req.lower()
        if req_l not in installed_libs and req_l.replace(" ", "_") not in installed_libs:
            missing.append(req)

    if not _find_joystick_header() and "joystick" not in installed_libs:
        missing.append("Joystick")

    return {
        "cli_ok": True,
        "avr_ok": avr_ok,
        "esp32_ok": esp32_ok,
        "libs_missing": missing,
        "ready": cli_ok and avr_ok and len(missing) == 0,
        "cli_path": cli,
    }


def _install_joystick_library(log_cb: Callable[[str], None]) -> bool:
    """Descarga e instala la librería Joystick de MHeironimus sin requerir Git."""
    libs_dir = get_bundled_libs_dir()
    os.makedirs(libs_dir, exist_ok=True)
    target_dir = os.path.join(libs_dir, "Joystick")
    zip_path = os.path.join(libs_dir, "_joystick_tmp.zip")
    try:
        log_cb("Descargando librería Joystick (MHeironimus)...")
        urllib.request.urlretrieve(JOYSTICK_ZIP_URL, zip_path)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(libs_dir)
        extracted = os.path.join(libs_dir, "ArduinoJoystickLibrary-master")
        if os.path.isdir(extracted):
            if os.path.isdir(target_dir):
                shutil.rmtree(target_dir, ignore_errors=True)
            shutil.move(extracted, target_dir)
        if os.path.isfile(zip_path):
            os.remove(zip_path)
        log_cb("✅ Librería Joystick instalada correctamente.")
        return True
    except Exception as e:
        log_cb(f"⚠️ No se pudo descargar Joystick automáticamente: {e}")
        return False


def setup_arduino_environment(log_cb: Callable[[str], None]) -> bool:
    """Instala automáticamente core arduino:avr y librerías necesarias."""
    cli = get_arduino_cli_path()
    status = check_arduino_environment()
    if not status["cli_ok"]:
        log_cb("❌ No se encontró arduino-cli.exe.")
        return False

    ok = True
    if not status["avr_ok"]:
        log_cb("Actualizando índice de placas Arduino...")
        subprocess.run([cli, "core", "update-index"], capture_output=True, text=True, creationflags=_creation_flags())
        log_cb("Instalando soporte de placas arduino:avr (Leonardo / Pro Micro / Nano / Uno)...")
        res = subprocess.run([cli, "core", "install", "arduino:avr"], capture_output=True, text=True, creationflags=_creation_flags())
        if res.returncode == 0:
            log_cb("✅ Core arduino:avr instalado.")
        else:
            log_cb(f"❌ Error instalando core arduino:avr:\n{res.stderr or res.stdout}")
            ok = False

    for lib in status["libs_missing"]:
        if lib == "Joystick":
            if not _install_joystick_library(log_cb):
                ok = False
        else:
            log_cb(f"Instalando librería '{lib}'...")
            res = subprocess.run([cli, "lib", "install", lib], capture_output=True, text=True, creationflags=_creation_flags())
            if res.returncode == 0:
                log_cb(f"✅ Librería '{lib}' instalada.")
            else:
                log_cb(f"⚠️ Error instalando '{lib}': {res.stderr or res.stdout}")
                ok = False

    return ok


def install_arduino_drivers(log_cb: Callable[[str], None]) -> bool:
    """Instala los drivers USB oficiales de Arduino incluidos en arduino:avr."""
    local_app = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    avr_base = os.path.join(local_app, "Arduino15", "packages", "arduino", "hardware", "avr")
    if not os.path.isdir(avr_base):
        log_cb("⚠️ No se encontró la carpeta de drivers AVR (se instalarán al configurar Arduino).")
        return False

    dpinst = None
    inf_files: list[str] = []
    for root, _, files in os.walk(avr_base):
        if os.path.basename(root).lower() == "drivers":
            for f in files:
                fl = f.lower()
                if fl == "dpinst-amd64.exe":
                    dpinst = os.path.join(root, f)
                elif fl.endswith(".inf"):
                    inf_files.append(os.path.join(root, f))

    if dpinst and os.path.isfile(dpinst):
        log_cb("Instalando drivers USB Arduino (dpinst-amd64)…")
        try:
            res = subprocess.run([dpinst, "/S", "/SE", "/SW"], capture_output=True, text=True, creationflags=_creation_flags())
            if res.returncode in (0, 256, 512):
                log_cb("✅ Drivers USB Arduino instalados.")
                return True
        except OSError as e:
            if getattr(e, "winerror", None) == 740:
                log_cb("Solicitando permisos de administrador para instalar drivers USB…")
                ps_cmd = (
                    f"$p = Start-Process -FilePath '{dpinst.replace(chr(39), chr(39)*2)}' "
                    f"-ArgumentList '/S /SE /SW' -Verb RunAs -Wait -PassThru; exit $p.ExitCode"
                )
                try:
                    res_uac = subprocess.run(
                        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
                        capture_output=True,
                        text=True,
                        creationflags=_creation_flags(),
                    )
                    if res_uac.returncode in (0, 256, 512):
                        log_cb("✅ Drivers USB Arduino instalados.")
                        return True
                except Exception:
                    pass
                log_cb("ℹ️ Instalación de drivers cancelada o sin permisos (Windows 10/11 suele detectarlos automáticamente).")
                return False
        except Exception:
            pass

    if inf_files:
        log_cb("Registrando drivers USB Arduino (.inf)…")
        ok_any = False
        for inf in inf_files:
            try:
                res = subprocess.run(["pnputil", "/add-driver", inf, "/install"], capture_output=True, text=True, creationflags=_creation_flags())
                if res.returncode == 0:
                    ok_any = True
            except Exception:
                pass
        if ok_any:
            log_cb("✅ Drivers USB Arduino registrados.")
            return True

    log_cb("ℹ️ Drivers USB omitidos (Windows 10/11 suele detectarlos automáticamente).")
    return False


def generate_dynamic_buttonbox_ino(elementos_circuito_ui: list, sketch_dir: str) -> str:
    """Genera firmware_buttonbox.ino en sketch_dir según el circuito diseñado."""
    os.makedirs(sketch_dir, exist_ok=True)
    ino_name = os.path.basename(os.path.normpath(sketch_dir)) + ".ino"
    target_ino = os.path.join(sketch_dir, ino_name)

    def parsear_pin(pin_texto: str) -> str:
        m = re.search(r"Pin\s+([A-Za-z0-9]+)", pin_texto)
        if m:
            return m.group(1)
        partes = pin_texto.replace("Pin", "").strip().split()
        return partes[0] if partes else "-1"

    tiene_matriz = False
    if elementos_circuito_ui:
        tiene_matriz = any(
            "Matriz" in combo_func.get()
            for _, chk, combo_func in elementos_circuito_ui
            if chk.get()
        )

    if tiene_matriz:
        ruta_leonardo = get_resource_path("version_leonardo_r3", "firmware_leonardo_r3", "firmware_leonardo_r3.ino")
        if os.path.isfile(ruta_leonardo):
            with open(ruta_leonardo, "r", encoding="utf-8") as f_src:
                codigo_ino = f_src.read()
            with open(target_ino, "w", encoding="utf-8") as f_dst:
                f_dst.write(codigo_ino)
            return target_ino

    pines_sliders = {i: "-1" for i in range(1, 7)}
    pines_encoders = {i: {"a": "-1", "b": "-1"} for i in range(1, 7)}
    botones_activos: list[tuple[str, str]] = []

    if elementos_circuito_ui:
        for pin_nombre, chk_var, combo_func in elementos_circuito_ui:
            if not chk_var.get():
                continue
            func = combo_func.get()
            if func == "Libre":
                continue
            pin_num = parsear_pin(pin_nombre)

            if "Eje 1" in func or "Slider 1" in func:
                pines_sliders[1] = pin_num
            elif "Eje 2" in func or "Slider 2" in func:
                pines_sliders[2] = pin_num
            elif "Eje 3" in func or "Slider 3" in func:
                pines_sliders[3] = pin_num
            elif "Eje 4" in func or "Slider 4" in func:
                pines_sliders[4] = pin_num
            elif "Eje 5" in func:
                pines_sliders[5] = pin_num
            elif "Eje 6" in func:
                pines_sliders[6] = pin_num
            elif "Botón" in func or "Boton" in func:
                botones_activos.append((func, pin_num))
            elif "Encoder" in func:
                m_enc = re.search(r"Encoder\s+(\d+)", func)
                if m_enc:
                    idx_e = int(m_enc.group(1))
                    if 1 <= idx_e <= 6:
                        if func.rstrip().endswith("A") or " A" in func:
                            pines_encoders[idx_e]["a"] = pin_num
                        elif func.rstrip().endswith("B") or " B" in func:
                            pines_encoders[idx_e]["b"] = pin_num
    else:
        pines_sliders = {1: "A0", 2: "A1", 3: "A2", 4: "A3", 5: "-1", 6: "-1"}
        pines_encoders = {
            1: {"a": "0", "b": "1"},
            2: {"a": "2", "b": "3"},
            3: {"a": "4", "b": "5"},
            4: {"a": "6", "b": "7"},
            5: {"a": "8", "b": "9"},
            6: {"a": "10", "b": "11"},
        }

    def clave_natural(texto: str):
        return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", texto)]

    botones_activos.sort(key=lambda par: clave_natural(par[0]))
    num_btns = len(botones_activos)
    num_btn_slots = max(6, num_btns)
    pines_btn_array = [b[1] for b in botones_activos] + ["-1"] * (num_btn_slots - num_btns)
    btn_array_str = ", ".join(pines_btn_array)

    tiene_eje5_6 = (pines_sliders[5] != "-1" or pines_sliders[6] != "-1")
    z_enable = "true" if tiene_eje5_6 else "false"
    num_sliders_envio = 6 if tiene_eje5_6 else 4

    codigo_ino = f"""/*
  Firmware dinámico: hasta 6 Sliders (0-1023 con calibración EEPROM) + {num_btns} Botones + 6 Encoders Rotativos
  Generado automáticamente por SP2_CockpitMaker
*/
#include <EEPROM.h>
#include <Joystick.h>

Joystick_ Joystick(JOYSTICK_DEFAULT_REPORT_ID, JOYSTICK_TYPE_JOYSTICK,
  32, 0,
  true, true, {z_enable},
  true, true, {z_enable});

const int pinSliders[6] = {{{pines_sliders[1]}, {pines_sliders[2]}, {pines_sliders[3]}, {pines_sliders[4]}, {pines_sliders[5]}, {pines_sliders[6]}}};
const int NUM_SLIDERS_ENVIO = {num_sliders_envio};

#define AXIS_CAL_MAGIC 0x43414C31UL
struct AxisCalBlock {{
  uint32_t magic;
  int16_t minVal[6];
  int16_t maxVal[6];
  uint8_t invert[6];
}};
AxisCalBlock axisCal;
char calRxBuf[48];
uint8_t calRxLen = 0;

void resetearCalibracionEjes(bool guardar) {{
  axisCal.magic = AXIS_CAL_MAGIC;
  for (int i = 0; i < 6; i++) {{
    axisCal.minVal[i] = 0;
    axisCal.maxVal[i] = 1023;
    axisCal.invert[i] = 0;
  }}
  if (guardar) EEPROM.put(0, axisCal);
}}

void cargarCalibracionEjes() {{
  EEPROM.get(0, axisCal);
  if (axisCal.magic != AXIS_CAL_MAGIC) {{
    resetearCalibracionEjes(false);
    return;
  }}
  for (int i = 0; i < 6; i++) {{
    if (axisCal.minVal[i] < 0 || axisCal.minVal[i] > 1023) axisCal.minVal[i] = 0;
    if (axisCal.maxVal[i] < 0 || axisCal.maxVal[i] > 1023) axisCal.maxVal[i] = 1023;
    if (axisCal.minVal[i] == axisCal.maxVal[i]) {{ axisCal.minVal[i] = 0; axisCal.maxVal[i] = 1023; }}
    axisCal.invert[i] = axisCal.invert[i] ? 1 : 0;
  }}
}}

void enviarCalibracionEjes() {{
  if (!Serial) return;
  Serial.print("CAL:VAL:");
  for (int i = 0; i < 6; i++) {{
    Serial.print(axisCal.minVal[i]); Serial.print(",");
    Serial.print(axisCal.maxVal[i]); Serial.print(",");
    Serial.print(axisCal.invert[i]);
    if (i < 5) Serial.print(";");
  }}
  Serial.println();
}}

int aplicarCalibracionEje(int idx, int raw) {{
  int lo = axisCal.minVal[idx];
  int hi = axisCal.maxVal[idx];
  if (lo == hi) return 512;
  long mapped;
  if (lo < hi) {{
    int cl = constrain(raw, lo, hi);
    mapped = ((long)(cl - lo) * 1023L) / (long)(hi - lo);
  }} else {{
    int cl = constrain(raw, hi, lo);
    mapped = ((long)(lo - cl) * 1023L) / (long)(lo - hi);
  }}
  if (axisCal.invert[idx]) mapped = 1023L - mapped;
  return (int)constrain(mapped, 0L, 1023L);
}}

void procesarCalSerial(char* line) {{
  if (strncmp(line, "CAL:", 4) != 0) return;
  char* cmd = line + 4;
  if (strncmp(cmd, "SET:", 4) == 0) {{
    char* savePtr = nullptr;
    char* p0 = strtok_r(cmd + 4, ",", &savePtr);
    char* p1 = strtok_r(nullptr, ",", &savePtr);
    char* p2 = strtok_r(nullptr, ",", &savePtr);
    char* p3 = strtok_r(nullptr, ",", &savePtr);
    if (p0 && p1 && p2) {{
      int idx = atoi(p0);
      int mn  = constrain(atoi(p1), 0, 1023);
      int mx  = constrain(atoi(p2), 0, 1023);
      int inv = (p3 && atoi(p3) != 0) ? 1 : 0;
      if (idx >= 0 && idx < 6 && mn != mx) {{
        axisCal.magic = AXIS_CAL_MAGIC;
        axisCal.minVal[idx] = (int16_t)mn;
        axisCal.maxVal[idx] = (int16_t)mx;
        axisCal.invert[idx] = (uint8_t)inv;
        if (Serial) {{
          Serial.print("CAL:OK:");
          Serial.print(idx); Serial.print(",");
          Serial.print(mn); Serial.print(",");
          Serial.print(mx); Serial.print(",");
          Serial.println(inv);
        }}
      }}
    }}
  }} else if (strcmp(cmd, "SAVE") == 0) {{
    axisCal.magic = AXIS_CAL_MAGIC;
    EEPROM.put(0, axisCal);
    if (Serial) Serial.println("CAL:SAVED");
  }} else if (strcmp(cmd, "RESET") == 0) {{
    resetearCalibracionEjes(true);
    if (Serial) Serial.println("CAL:RESET_OK");
    enviarCalibracionEjes();
  }} else if (strcmp(cmd, "GET") == 0) {{
    enviarCalibracionEjes();
  }}
}}

void leerCalSerial() {{
  while (Serial.available() > 0) {{
    char c = (char)Serial.read();
    if (c == '\\n' || c == '\\r') {{
      if (calRxLen > 0) {{
        calRxBuf[calRxLen] = '\\0';
        procesarCalSerial(calRxBuf);
        calRxLen = 0;
      }}
    }} else if (calRxLen < sizeof(calRxBuf) - 1) {{
      calRxBuf[calRxLen++] = c;
    }}
  }}
}}

const int NUM_BTNS = {num_btn_slots};
const int pinBotones[{num_btn_slots}] = {{{btn_array_str}}};

const int pinEncA[6] = {{{pines_encoders[1]['a']}, {pines_encoders[2]['a']}, {pines_encoders[3]['a']}, {pines_encoders[4]['a']}, {pines_encoders[5]['a']}, {pines_encoders[6]['a']}}};
const int pinEncB[6] = {{{pines_encoders[1]['b']}, {pines_encoders[2]['b']}, {pines_encoders[3]['b']}, {pines_encoders[4]['b']}, {pines_encoders[5]['b']}, {pines_encoders[6]['b']}}};

int lastState[6] = {{0, 0, 0, 0, 0, 0}};
int encPos[6] = {{125, 125, 125, 125, 125, 125}};
unsigned long lastSerialTime = 0;

void setup() {{
  Serial.begin(115200);
  cargarCalibracionEjes();
  Joystick.begin();

  Joystick.setXAxisRange(0, 1023);
  Joystick.setYAxisRange(0, 1023);
  Joystick.setRxAxisRange(0, 1023);
  Joystick.setRyAxisRange(0, 1023);
  if (NUM_SLIDERS_ENVIO > 4) {{
    Joystick.setZAxisRange(0, 1023);
    Joystick.setRzAxisRange(0, 1023);
  }}

  for (int i = 0; i < NUM_BTNS; i++) {{
    if (pinBotones[i] >= 0) pinMode(pinBotones[i], INPUT_PULLUP);
  }}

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
  leerCalSerial();

  int s[6];
  int sCal[6];
  for (int i = 0; i < 6; i++) {{
    s[i] = (pinSliders[i] >= 0) ? analogRead(pinSliders[i]) : 0;
    sCal[i] = (pinSliders[i] >= 0) ? aplicarCalibracionEje(i, s[i]) : 0;
  }}

  Joystick.setXAxis(sCal[0]);
  Joystick.setYAxis(sCal[1]);
  Joystick.setRxAxis(sCal[2]);
  Joystick.setRyAxis(sCal[3]);
  if (NUM_SLIDERS_ENVIO > 4) {{
    Joystick.setZAxis(sCal[4]);
    Joystick.setRzAxis(sCal[5]);
  }}

  int b[{num_btn_slots}];
  for (int i = 0; i < NUM_BTNS; i++) {{
    b[i] = (pinBotones[i] >= 0) ? !digitalRead(pinBotones[i]) : 0;
    Joystick.setButton(i, b[i]);
  }}

  for (int i = 0; i < 6; i++) {{
    procesarEncoder(i, 12 + (i * 2), 12 + (i * 2) + 1);
  }}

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
    with open(target_ino, "w", encoding="utf-8") as f:
        f.write(codigo_ino)
    return target_ino


CURRENT_CIRCUIT_LABEL = "(Circuito actual del diseñador)"
NO_INPUT_PROFILE_LABEL = "(Sin entradas — solo salidas Multi Controlador)"
MANUAL_PINS_ONLY_LABEL = "(Solo botones manuales indicados abajo)"
PROFILE_PRESET_PREFIX = "📋 Perfil Diseñador: "


class _ValueHolder:
    """Imita tk.Variable/CTkComboBox con .get() para usar perfiles guardados."""

    def __init__(self, value):
        self._value = value

    def get(self):
        return self._value


def list_circuit_profiles() -> list[str]:
    """Nombres de perfiles guardados en el Diseñador de circuito (circuito_*.json)."""
    folder = os.path.join(get_data_dir(), "firmware_buttonbox", "perfiles_circuitos")
    names: list[str] = []
    if os.path.isdir(folder):
        for fname in sorted(os.listdir(folder)):
            if fname.startswith("circuito_") and fname.endswith(".json"):
                names.append(fname[len("circuito_"):-len(".json")])
    return names


def load_circuit_profile_elements(name: str) -> list:
    """Carga un perfil del Diseñador como lista (pin, chk, func) compatible con el generador."""
    path = os.path.join(get_data_dir(), "firmware_buttonbox", "perfiles_circuitos", f"circuito_{name}.json")
    with open(path, "r", encoding="utf-8") as f:
        datos = json.load(f)
    return [
        (item.get("pin", ""), _ValueHolder(bool(item.get("activo", False))), _ValueHolder(item.get("funcion", "Libre")))
        for item in datos
    ]


def get_all_firmware_choices() -> list[str]:
    """Devuelve todos los presets fijos + cada perfil guardado en el Diseñador."""
    preset_keys = list(FIRMWARE_PRESETS.keys())
    choices = [preset_keys[0]]
    for prof in list_circuit_profiles():
        choices.append(f"{PROFILE_PRESET_PREFIX}{prof}")
    choices.extend(preset_keys[1:])
    return choices


def get_preset_info(choice: str) -> dict:
    """Obtiene metadatos tanto de un preset fijo como de un perfil dinámico del Diseñador."""
    if choice.startswith(PROFILE_PRESET_PREFIX):
        prof = choice[len(PROFILE_PRESET_PREFIX):].strip()
        return {
            "mode": "designer_profile",
            "profile": prof,
            "default_board": "Arduino Leonardo R3 (ATmega32U4)",
            "desc": f"Entrada + Salida: graba los botones/ejes/encoders del perfil '{prof}' + salidas de telemetría SP2 (WS2812, LEDs, Servos, PWM, TM1637).",
        }
    return FIRMWARE_PRESETS.get(
        choice,
        {
            "mode": "dynamic_buttonbox",
            "default_board": "Arduino Leonardo R3 (ATmega32U4)",
            "desc": "Firmware dinámico Entrada + Salida.",
        },
    )


def _extract_pin_token(pin_texto: str) -> str:
    txt = str(pin_texto).strip()
    if not txt:
        return ""
    m = re.search(r"Pin\s+([A-Za-z0-9]+)", txt, flags=re.IGNORECASE)
    if m:
        return m.group(1).upper()
    partes = txt.replace("Pin", "").strip().split()
    if not partes:
        return ""
    tok = re.sub(r"[^A-Za-z0-9]", "", partes[0]).upper()
    return tok


def _is_valid_arduino_pin(tok: str) -> bool:
    if not tok:
        return False
    if tok.isdigit():
        return 0 <= int(tok) <= 53
    return bool(re.match(r"^A[0-9]{1,2}$", tok))


def build_combined_io_plan(
    elementos_circuito_ui: list | None = None,
    extra_btn_pins: str = "",
    telemetry_channels: list[dict] | None = None,
    fqbn: str = "arduino:avr:leonardo",
) -> dict:
    """Analiza entradas (Diseñador + pines manuales) y salidas (Multi-Arduino) resolviendo conflictos."""
    channels = telemetry_channels or []
    reserved_output_pins: dict[str, str] = {}
    output_summary: list[str] = []
    conflicts: list[str] = []

    ws_enabled = False
    ws_pin = "-1"
    ws_strip_pins = ["-1", "-1", "-1", "-1"]
    max_ws_leds = 11

    b_modes = [0] * 16       # 0=off, 1=digital, 2=ws2812
    b_dig_pins = ["-1"] * 16
    b_ws_idx = list(range(16))
    b_ws_col = [1] * 16

    servo_pins = ["-1", "-1", "-1", "-1"]
    motor_pins = [("-1", "-1", "-1") for _ in range(4)]
    d1_dio, d1_clk = "-1", "-1"
    d2_dio, d2_clk = "-1", "-1"
    special_tft_mode = None

    if fqbn.startswith("esp32:"):
        tft_pins = ["12", "11", "10", "9", "8", "7"] if "esp32s3" in fqbn else ["18", "23", "5", "16", "17", "4"]
        for tp in tft_pins:
            reserved_output_pins[tp] = "Pantalla TFT GC9A01"

    for ch in channels:
        cid = str(ch.get("channel", "")).strip().upper()
        ctype = str(ch.get("type", "")).strip()
        pins_raw = str(ch.get("pins", "")).strip()
        parts = [_extract_pin_token(p) for p in pins_raw.split(",") if _extract_pin_token(p)]

        if ctype in ('Pantalla TFT Redonda 1.28"', "Pantalla TFT — Reloj / Indicador (Dato)"):
            if fqbn.startswith("esp32:"):
                special_tft_mode = "tft_esp32_map"
                tft_pins = ["12", "11", "10", "9", "8", "7"] if "esp32s3" in fqbn else ["18", "23", "5", "16", "17", "4"]
                output_summary.append(f"{cid}: {ctype} ← {ch.get('var', '')} (SPI {','.join(tft_pins)})")
            else:
                special_tft_mode = "tft_round"
                output_summary.append(f"{cid}: {ctype} ← {ch.get('var', '')} (SPI Nano 10,8,9)")
            continue
        if "Mapa Navegación TFT" in ctype or ctype.startswith("Pantalla TFT —"):
            special_tft_mode = "tft_esp32_map"
            tft_pins = ["12", "11", "10", "9", "8", "7"] if "esp32s3" in fqbn else ["18", "23", "5", "16", "17", "4"]
            for tp in tft_pins:
                reserved_output_pins[tp] = "Pantalla TFT GC9A01"
            output_summary.append(f"{cid}: {ctype} (SPI pines {','.join(tft_pins)})")
            continue

        if ctype == "Tira LED (WS2812)":
            p = parts[0] if parts and _is_valid_arduino_pin(parts[0]) else "8"
            s_idx = (int(cid[1:]) - 1) if (cid in ("L1", "L2", "L3", "L4")) else 0
            ws_strip_pins[s_idx] = p
            if s_idx == 0:
                ws_enabled = True
                ws_pin = p
            try:
                max_ws_leds = max(max_ws_leds, min(60, int(float(ch.get("max", 15)))))
            except (TypeError, ValueError):
                max_ws_leds = max(max_ws_leds, 15)
            reserved_output_pins[p] = f"{cid} Tira WS2812"
            output_summary.append(f"{cid}: Tira WS2812 en Pin {p} (hasta {max_ws_leds} LEDs) ← {ch.get('var', '')}")

        elif ctype == "LED WS2812 Individual (ON/OFF)" and cid.startswith("B") and cid[1:].isdigit():
            idx_b = int(cid[1:]) - 1
            if 0 <= idx_b < 16:
                p = parts[0] if parts and _is_valid_arduino_pin(parts[0]) else (ws_pin if ws_pin != "-1" else "8")
                led_num = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else (idx_b + 1)
                led_num = max(1, min(60, led_num))
                try:
                    col = max(1, min(7, int(round(float(ch.get("max", 1))))))
                except (TypeError, ValueError):
                    col = 1
                ws_enabled = True
                ws_pin = p
                max_ws_leds = max(max_ws_leds, led_num)
                b_modes[idx_b] = 2
                b_ws_idx[idx_b] = led_num - 1
                b_ws_col[idx_b] = col
                reserved_output_pins[p] = "Tira WS2812"
                output_summary.append(f"{cid}: WS2812 Pin {p}, LED #{led_num} (Color {col}) ← {ch.get('var', '')}")

        elif ctype == "LED Botonera (ON/OFF)" and cid.startswith("B") and cid[1:].isdigit():
            idx_b = int(cid[1:]) - 1
            if 0 <= idx_b < 16 and parts and _is_valid_arduino_pin(parts[0]):
                p = parts[0]
                b_modes[idx_b] = 1
                b_dig_pins[idx_b] = p
                reserved_output_pins[p] = f"{cid} LED"
                output_summary.append(f"{cid}: LED Digital en Pin {p} ← {ch.get('var', '')}")

        elif ctype == "Servo (0-180°)" and parts and _is_valid_arduino_pin(parts[0]):
            p = parts[0]
            if p in reserved_output_pins:
                conflicts.append(
                    f"¡OJO! El Pin {p} de {cid} choca con {reserved_output_pins[p]}. Usa un pin libre (ej. GPIO 4, 5, 6, 2 o 13 en ESP32-S3 SuperMini)."
                )
            else:
                s_idx = (int(cid[1:]) - 1) if cid in ("S1", "S2", "S3", "S4") else 0
                servo_pins[s_idx] = p
                reserved_output_pins[p] = f"{cid} Servo"
                output_summary.append(f"{cid}: Servo en Pin {p} ← {ch.get('var', '')}")

        elif ctype in ("Ventilador / Motor (PWM 0-255)", "Ventilador / Motor HW-095 (L298N)") and parts and _is_valid_arduino_pin(parts[0]):
            midx = (int(cid[1:]) - 1) if cid in ("M1", "M2", "M3", "M4") else 0
            ena = parts[0]
            in1 = parts[1] if len(parts) >= 2 and _is_valid_arduino_pin(parts[1]) else "-1"
            in2 = parts[2] if len(parts) >= 3 and _is_valid_arduino_pin(parts[2]) else "-1"
            motor_pins[midx] = (ena, in1, in2)
            reserved_output_pins[ena] = f"{cid} ENA/PWM"
            if in1 != "-1":
                reserved_output_pins[in1] = f"{cid} IN1"
            if in2 != "-1":
                reserved_output_pins[in2] = f"{cid} IN2"
            if in1 != "-1" and in2 != "-1":
                output_summary.append(f"{cid}: HW-095 (ENA={ena}, IN1={in1}, IN2={in2}) ← {ch.get('var', '')}")
            elif in1 != "-1":
                output_summary.append(f"{cid}: Motor (PWM={ena}, DIR={in1}) ← {ch.get('var', '')}")
            else:
                output_summary.append(f"{cid}: Motor/PWM en Pin {ena} ← {ch.get('var', '')}")

        elif ctype == "Pantalla TM1637 (6 dígitos)" and len(parts) >= 2:
            if _is_valid_arduino_pin(parts[0]) and _is_valid_arduino_pin(parts[1]):
                if cid == "D2":
                    d2_dio, d2_clk = parts[0], parts[1]
                else:
                    d1_dio, d1_clk = parts[0], parts[1]
                reserved_output_pins[parts[0]] = f"{cid} DIO"
                reserved_output_pins[parts[1]] = f"{cid} CLK"
                output_summary.append(f"{cid}: TM1637 DIO={parts[0]}, CLK={parts[1]} ← {ch.get('var', '')}")

    # --- Entradas ---
    sliders = {i: "-1" for i in range(1, 7)}
    encoders = {i: {"a": "-1", "b": "-1"} for i in range(1, 7)}
    botones: list[tuple[str, str]] = []
    used_input_pins: set[str] = set()
    tiene_matriz = False

    if elementos_circuito_ui:
        tiene_matriz = any(
            "Matriz" in combo_func.get()
            for _, chk, combo_func in elementos_circuito_ui
            if chk.get()
        )
        for pin_nombre, chk_var, combo_func in elementos_circuito_ui:
            if not chk_var.get():
                continue
            func = str(combo_func.get()).strip()
            if not func or func == "Libre":
                continue
            pin_tok = _extract_pin_token(pin_nombre)
            if not _is_valid_arduino_pin(pin_tok):
                continue
            if pin_tok in reserved_output_pins:
                conflicts.append(
                    f"Pin {pin_tok} reservado para salida ({reserved_output_pins[pin_tok]}); se omite '{func}'."
                )
                continue

            if "Eje 1" in func or "Slider 1" in func:
                sliders[1] = pin_tok
                used_input_pins.add(pin_tok)
            elif "Eje 2" in func or "Slider 2" in func:
                sliders[2] = pin_tok
                used_input_pins.add(pin_tok)
            elif "Eje 3" in func or "Slider 3" in func:
                sliders[3] = pin_tok
                used_input_pins.add(pin_tok)
            elif "Eje 4" in func or "Slider 4" in func:
                sliders[4] = pin_tok
                used_input_pins.add(pin_tok)
            elif "Eje 5" in func:
                sliders[5] = pin_tok
                used_input_pins.add(pin_tok)
            elif "Eje 6" in func:
                sliders[6] = pin_tok
                used_input_pins.add(pin_tok)
            elif "Botón" in func or "Boton" in func:
                botones.append((func, pin_tok))
                used_input_pins.add(pin_tok)
            elif "Tira LED WS2812" in func:
                m_ws = re.search(r"#(\d+)", func)
                idx_ws = int(m_ws.group(1)) if m_ws else 1
                idx_ws = max(1, min(4, idx_ws))
                if ws_strip_pins[idx_ws - 1] == "-1":
                    ws_strip_pins[idx_ws - 1] = pin_tok
                if idx_ws == 1 and not ws_enabled:
                    ws_enabled = True
                    ws_pin = pin_tok
                reserved_output_pins[pin_tok] = f"L{idx_ws} Tira WS2812"
                output_summary.append(f"L{idx_ws}: Tira WS2812 (Diseñador) en Pin {pin_tok}")
            elif "Servo" in func:
                m_srv = re.search(r"Servo\s*(\d+)", func)
                idx_s = int(m_srv.group(1)) if m_srv else 1
                idx_s = max(1, min(4, idx_s))
                if servo_pins[idx_s - 1] == "-1":
                    servo_pins[idx_s - 1] = pin_tok
                if pin_tok not in reserved_output_pins:
                    reserved_output_pins[pin_tok] = f"S{idx_s} Servo"
                output_summary.append(f"S{idx_s}: Servo (Diseñador) en Pin {pin_tok}")
            elif "Ventilador" in func or "HW-095" in func:
                m_mot = re.search(r"(?:M|Ventilador\s*)(\d+)", func, flags=re.IGNORECASE)
                idx_m = (max(1, min(4, int(m_mot.group(1)))) - 1) if m_mot else 0
                ena, in1, in2 = motor_pins[idx_m]
                func_u = func.upper()
                if "IN1" in func_u:
                    if in1 == "-1":
                        in1 = pin_tok
                    role_lbl = f"M{idx_m + 1} IN1"
                elif "IN2" in func_u:
                    if in2 == "-1":
                        in2 = pin_tok
                    role_lbl = f"M{idx_m + 1} IN2"
                else:
                    if ena == "-1":
                        ena = pin_tok
                    role_lbl = f"M{idx_m + 1} ENA/PWM"
                motor_pins[idx_m] = (ena, in1, in2)
                if pin_tok not in reserved_output_pins:
                    reserved_output_pins[pin_tok] = role_lbl
                output_summary.append(f"{role_lbl} (Diseñador) en Pin {pin_tok}")
            elif "TFT" in func:
                if pin_tok not in reserved_output_pins:
                    reserved_output_pins[pin_tok] = func
                output_summary.append(f"{func} (Diseñador) en Pin {pin_tok}")
            elif "Encoder" in func:
                m_enc = re.search(r"Encoder\s+(\d+)", func)
                if m_enc:
                    idx_e = int(m_enc.group(1))
                    if 1 <= idx_e <= 6:
                        if func.rstrip().endswith("A") or " A" in func:
                            encoders[idx_e]["a"] = pin_tok
                            used_input_pins.add(pin_tok)
                        elif func.rstrip().endswith("B") or " B" in func:
                            encoders[idx_e]["b"] = pin_tok
                            used_input_pins.add(pin_tok)

    def _nat_key(texto: str):
        return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", texto)]

    botones.sort(key=lambda par: _nat_key(par[0]))

    # Pines de botones manuales adicionales (ej. "2,3,4,5,6,7,9,10,11,12,13")
    if extra_btn_pins.strip():
        for raw_tok in re.split(r"[,;\s]+", extra_btn_pins.strip()):
            pt = _extract_pin_token(raw_tok)
            if not _is_valid_arduino_pin(pt):
                continue
            if pt in reserved_output_pins:
                conflicts.append(
                    f"Pin {pt} reservado para salida ({reserved_output_pins[pt]}); se omite de botones manuales."
                )
                continue
            if pt in used_input_pins:
                continue
            used_input_pins.add(pt)
            botones.append((f"Botón {len(botones) + 1}", pt))

    max_ws_leds = max(max_ws_leds, len(botones), 16)
    max_ws_leds = min(60, max_ws_leds)

    input_summary: list[str] = []
    for label, p in botones:
        input_summary.append(f"Pin {p:<4} → {label}")
    for idx_e in range(1, 7):
        pa, pb = encoders[idx_e]["a"], encoders[idx_e]["b"]
        if pa != "-1" and pb != "-1":
            input_summary.append(f"Pines {pa},{pb} → Encoder {idx_e} (Rotor A/B)")
    for idx_s in range(1, 7):
        ps = sliders[idx_s]
        if ps != "-1":
            input_summary.append(f"Pin {ps:<4} → Eje / Slider {idx_s}")

    use_hid = fqbn == "arduino:avr:leonardo"
    use_avr_servo = not fqbn.startswith("esp32:")

    return {
        "fqbn": fqbn,
        "use_hid": use_hid,
        "use_avr_servo": use_avr_servo,
        "tiene_matriz": tiene_matriz and not channels,
        "special_tft_mode": special_tft_mode,
        "ws_enabled": ws_enabled,
        "ws_pin": ws_pin,
        "ws_strip_pins": ws_strip_pins,
        "max_ws_leds": max_ws_leds,
        "b_modes": b_modes,
        "b_dig_pins": b_dig_pins,
        "b_ws_idx": b_ws_idx,
        "b_ws_col": b_ws_col,
        "servo_pins": servo_pins,
        "servo1_pin": servo_pins[0],
        "servo2_pin": servo_pins[1],
        "motor_pin": motor_pins[0][0],
        "motor_pins": motor_pins,
        "d1_dio": d1_dio,
        "d1_clk": d1_clk,
        "d2_dio": d2_dio,
        "d2_clk": d2_clk,
        "sliders": sliders,
        "encoders": encoders,
        "botones": botones,
        "input_summary": input_summary,
        "output_summary": output_summary,
        "conflicts": conflicts,
    }


def generate_combined_arduino_ino(
    sketch_dir: str,
    elementos_circuito_ui: list | None = None,
    extra_btn_pins: str = "",
    telemetry_channels: list[dict] | None = None,
    fqbn: str = "arduino:avr:leonardo",
) -> str:
    """Genera un sketch unificado de Entrada (HID/Serial) + Salida (Telemetría SP2)."""
    os.makedirs(sketch_dir, exist_ok=True)
    ino_name = os.path.basename(os.path.normpath(sketch_dir)) + ".ino"
    target_ino = os.path.join(sketch_dir, ino_name)

    plan = build_combined_io_plan(elementos_circuito_ui, extra_btn_pins, telemetry_channels, fqbn)

    if plan["tiene_matriz"]:
        ruta_leonardo = get_resource_path("version_leonardo_r3", "firmware_leonardo_r3", "firmware_leonardo_r3.ino")
        if os.path.isfile(ruta_leonardo):
            shutil.copy2(ruta_leonardo, target_ino)
            return target_ino

    botones = plan["botones"]
    sliders = plan["sliders"]
    encoders = plan["encoders"]
    use_hid = plan["use_hid"]
    use_servo = plan["use_avr_servo"]

    num_btns = len(botones)
    num_btn_slots = max(1, num_btns)
    btn_pins_arr = ", ".join([p for _, p in botones]) if num_btns > 0 else "-1"

    tiene_sliders = any(sliders[i] != "-1" for i in range(1, 7))
    tiene_eje5_6 = sliders[5] != "-1" or sliders[6] != "-1"
    num_sliders_envio = 6 if tiene_eje5_6 else 4
    sliders_arr = ", ".join([sliders[i] for i in range(1, 7)])
    enc_a_arr = ", ".join([encoders[i]["a"] for i in range(1, 7)])
    enc_b_arr = ", ".join([encoders[i]["b"] for i in range(1, 7)])

    hid_total_btns = max(32, num_btns + 12)
    enc_btn_base = max(12, num_btns)
    axis_xy_en = "true" if tiene_sliders else "false"
    axis_z_en = "true" if tiene_eje5_6 else "false"

    b_modes_arr = ", ".join(str(x) for x in plan["b_modes"])
    b_dig_arr = ", ".join(str(x) for x in plan["b_dig_pins"])
    b_ws_idx_arr = ", ".join(str(x) for x in plan["b_ws_idx"])
    b_ws_col_arr = ", ".join(str(x) for x in plan["b_ws_col"])
    ws_init_bool = "true" if plan["ws_enabled"] else "false"
    ws_extra_pins_arr = ", ".join(plan["ws_strip_pins"][1:4])
    servo_pins_arr = ", ".join(plan["servo_pins"])
    motor_ena_arr = ", ".join(m[0] for m in plan["motor_pins"])
    motor_in1_arr = ", ".join(m[1] for m in plan["motor_pins"])
    motor_in2_arr = ", ".join(m[2] for m in plan["motor_pins"])

    inc_lines = ["#include <EEPROM.h>", "#include <Adafruit_NeoPixel.h>"]
    if use_hid:
        inc_lines.append("#include <Joystick.h>")
    if use_servo:
        inc_lines.append("#include <Servo.h>")
    includes_block = "\n".join(inc_lines)

    hid_decl = ""
    if use_hid:
        hid_decl = f"""Joystick_ Joystick(
  JOYSTICK_DEFAULT_REPORT_ID,
  JOYSTICK_TYPE_JOYSTICK,
  {hid_total_btns}, 0,
  {axis_xy_en}, {axis_xy_en}, {axis_z_en},
  {axis_xy_en}, {axis_xy_en}, {axis_z_en}
);"""

    servo_decl = "Servo servos[4];" if use_servo else ""
    has_any_servo = any(p != "-1" for p in plan["servo_pins"])
    motor_pwm_freq_block = ""
    if use_servo and not has_any_servo:
        motor_pwm_freq_block = (
            "#if defined(__AVR_ATmega32U4__)\n"
            "  TCCR1B = (TCCR1B & 0xF8) | 0x02; // ~3.92 kHz estable para HW-095/L298N en Pines 9/10 (sin Servo)\n"
            "  TCCR3B = (TCCR3B & 0xF8) | 0x02; // ~3.92 kHz estable para HW-095/L298N en Pin 5\n"
            "#endif"
        )

    code = f"""/*
  =============================================================================
  SP2_CockpitMaker — Firmware Unificado ENTRADA + SALIDA
  - Entradas: {num_btns} botones, ejes analógicos y encoders ({'USB HID + Serial' if use_hid else 'Serial BTN:x'})
  - Salidas Telemetría SP2: Tira WS2812 (L1), LEDs WS2812 individuales (B1..B16),
    LEDs digitales (B1..B16), Servos (S1..S4), Motor PWM / HW-095 (M1..M4) y Displays TM1637 (D1,D2)
  =============================================================================
*/
{includes_block}

#define MAX_WS_LEDS   {plan['max_ws_leds']}
#define MAX_B_CH      16
#define REBOTE_MS     20UL

// --- Entradas ---
const int NUM_BTNS_REAL = {num_btns};
const int NUM_BTN_SLOTS = {num_btn_slots};
const int pinBotones[{num_btn_slots}] = {{{btn_pins_arr}}};
int btnEstable[{num_btn_slots}];
int btnUltima[{num_btn_slots}];
unsigned long btnTCambio[{num_btn_slots}];
uint8_t btnHidMode[{num_btn_slots}] = {{0}};
unsigned long btnHidPulseEnd[{num_btn_slots}] = {{0}};
int8_t btnLedIdx[{num_btn_slots}];
uint8_t btnLedCol[{num_btn_slots}];
uint8_t btnLedInv[{num_btn_slots}];

const int pinSliders[6] = {{{sliders_arr}}};
const int NUM_SLIDERS_ENVIO = {num_sliders_envio};
int lastAxis[6] = {{-10, -10, -10, -10, -10, -10}};

#define AXIS_CAL_MAGIC 0x43414C31UL
struct AxisCalBlock {{
  uint32_t magic;
  int16_t minVal[6];
  int16_t maxVal[6];
  uint8_t invert[6];
}};
AxisCalBlock axisCal;

void resetearCalibracionEjes(bool guardar) {{
  axisCal.magic = AXIS_CAL_MAGIC;
  for (int i = 0; i < 6; i++) {{
    axisCal.minVal[i] = 0;
    axisCal.maxVal[i] = 1023;
    axisCal.invert[i] = 0;
  }}
  if (guardar) EEPROM.put(0, axisCal);
}}

void cargarCalibracionEjes() {{
  EEPROM.get(0, axisCal);
  if (axisCal.magic != AXIS_CAL_MAGIC) {{
    resetearCalibracionEjes(false);
    return;
  }}
  for (int i = 0; i < 6; i++) {{
    if (axisCal.minVal[i] < 0 || axisCal.minVal[i] > 1023) axisCal.minVal[i] = 0;
    if (axisCal.maxVal[i] < 0 || axisCal.maxVal[i] > 1023) axisCal.maxVal[i] = 1023;
    if (axisCal.minVal[i] == axisCal.maxVal[i]) {{ axisCal.minVal[i] = 0; axisCal.maxVal[i] = 1023; }}
    axisCal.invert[i] = axisCal.invert[i] ? 1 : 0;
  }}
}}

void enviarCalibracionEjes() {{
  if (!Serial) return;
  Serial.print("CAL:VAL:");
  for (int i = 0; i < 6; i++) {{
    Serial.print(axisCal.minVal[i]); Serial.print(",");
    Serial.print(axisCal.maxVal[i]); Serial.print(",");
    Serial.print(axisCal.invert[i]);
    if (i < 5) Serial.print(";");
  }}
  Serial.println();
}}

int aplicarCalibracionEje(int idx, int raw) {{
  int lo = axisCal.minVal[idx];
  int hi = axisCal.maxVal[idx];
  if (lo == hi) return 512;
  long mapped;
  if (lo < hi) {{
    int cl = constrain(raw, lo, hi);
    mapped = ((long)(cl - lo) * 1023L) / (long)(hi - lo);
  }} else {{
    int cl = constrain(raw, hi, lo);
    mapped = ((long)(lo - cl) * 1023L) / (long)(lo - hi);
  }}
  if (axisCal.invert[idx]) mapped = 1023L - mapped;
  return (int)constrain(mapped, 0L, 1023L);
}}

const int pinEncA[6] = {{{enc_a_arr}}};
const int pinEncB[6] = {{{enc_b_arr}}};
int lastEncState[6] = {{0, 0, 0, 0, 0, 0}};
int encPos[6] = {{125, 125, 125, 125, 125, 125}};
int encPulseBtn[6] = {{-1, -1, -1, -1, -1, -1}};
unsigned long encPulseEnd[6] = {{0, 0, 0, 0, 0, 0}};
const int ENC_BTN_BASE = {enc_btn_base};

{hid_decl}

// --- Salidas Telemetría ---
bool wsEnabled = {ws_init_bool};
int pinWs2812 = {plan['ws_pin'] if plan['ws_enabled'] else -1};
Adafruit_NeoPixel tira(MAX_WS_LEDS, {plan['ws_pin'] if plan['ws_enabled'] else -1}, NEO_GRB + NEO_KHZ800);
int barraLedsCount = -1; // >=0 cuando se usa canal L1

// Tiras WS2812 adicionales (L2, L3, L4)
#define MAX_EXTRA_WS_LEDS 24
int pinWsExtra[3] = {{{ws_extra_pins_arr}}};
Adafruit_NeoPixel* tiraExtra[3] = {{nullptr, nullptr, nullptr}};
int barraExtra[3] = {{-1, -1, -1}};

// Modos B1..B16: 0 = sin asignar, 1 = LED digital, 2 = LED WS2812 individual
uint8_t bModo[MAX_B_CH]   = {{{b_modes_arr}}};
int     bDigPin[MAX_B_CH] = {{{b_dig_arr}}};
uint8_t bWsIdx[MAX_B_CH]  = {{{b_ws_idx_arr}}};
uint8_t bWsCol[MAX_B_CH]  = {{{b_ws_col_arr}}};
uint8_t bVal[MAX_B_CH]    = {{0}};

int pinServos[4] = {{{servo_pins_arr}}};
int curAng[4] = {{-1, -1, -1, -1}};
{servo_decl}

int pinMotorEna[4] = {{{motor_ena_arr}}};
int pinMotorIn1[4] = {{{motor_in1_arr}}};
int pinMotorIn2[4] = {{{motor_in2_arr}}};
int curPwm[4] = {{-1, -1, -1, -1}};

void configurarMotor(int idx, int ena, int in1, int in2) {{
  if (idx < 0 || idx >= 4) return;
  if (pinMotorEna[idx] == ena && pinMotorIn1[idx] == in1 && pinMotorIn2[idx] == in2 && curPwm[idx] >= 0) return;
  pinMotorEna[idx] = ena;
  pinMotorIn1[idx] = in1;
  pinMotorIn2[idx] = in2;
  if (ena >= 0) {{ pinMode(ena, OUTPUT); analogWrite(ena, 0); }}
  if (in1 >= 0) {{ pinMode(in1, OUTPUT); digitalWrite(in1, LOW); }}
  if (in2 >= 0) {{ pinMode(in2, OUTPUT); digitalWrite(in2, LOW); }}
  curPwm[idx] = -1;
}}

void escribirMotor(int idx, int pwm) {{
  if (idx < 0 || idx >= 4) return;
  int ena = pinMotorEna[idx];
  if (ena < 0) return;
  pwm = constrain(pwm, 0, 255);
  if (pwm == curPwm[idx]) return;
  bool wasRunning = (curPwm[idx] > 0);
  bool nowRunning = (pwm > 0);
  bool firstSet = (curPwm[idx] < 0);
  curPwm[idx] = pwm;
  int in1 = pinMotorIn1[idx];
  int in2 = pinMotorIn2[idx];
  if (firstSet || wasRunning != nowRunning) {{
    if (!nowRunning) {{
      if (in1 >= 0) digitalWrite(in1, LOW);
      if (in2 >= 0) digitalWrite(in2, LOW);
    }} else {{
      if (in1 >= 0) digitalWrite(in1, HIGH);
      if (in2 >= 0) digitalWrite(in2, LOW);
    }}
  }}
  analogWrite(ena, nowRunning ? pwm : 0);
}}

// --- TM1637 6 dígitos ---
const uint8_t SEG_DIGITS[] = {{ 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F }};
class TM1637_6D {{
  int _clk, _dio;
  void bitDelay() {{ delayMicroseconds(15); }}
  void start() {{
    pinMode(_dio, OUTPUT); digitalWrite(_clk, HIGH); digitalWrite(_dio, HIGH);
    bitDelay(); digitalWrite(_dio, LOW); bitDelay(); digitalWrite(_clk, LOW);
  }}
  void stop() {{
    pinMode(_dio, OUTPUT); digitalWrite(_clk, LOW); digitalWrite(_dio, LOW);
    bitDelay(); digitalWrite(_clk, HIGH); bitDelay(); digitalWrite(_dio, HIGH); bitDelay();
  }}
  void writeByte(uint8_t b) {{
    pinMode(_dio, OUTPUT);
    for (uint8_t i = 0; i < 8; i++) {{
      digitalWrite(_clk, LOW); bitDelay();
      digitalWrite(_dio, (b & 0x01) ? HIGH : LOW); bitDelay();
      digitalWrite(_clk, HIGH); bitDelay();
      b >>= 1;
    }}
    digitalWrite(_clk, LOW); pinMode(_dio, INPUT_PULLUP); bitDelay();
    digitalWrite(_clk, HIGH); bitDelay(); digitalWrite(_clk, LOW); pinMode(_dio, OUTPUT);
  }}
public:
  TM1637_6D() : _clk(-1), _dio(-1) {{}}
  bool active() const {{ return _clk >= 0 && _dio >= 0; }}
  void setPins(int dio, int clk) {{
    _dio = dio; _clk = clk;
    if (active()) begin(5);
  }}
  void begin(uint8_t brightness = 5) {{
    if (!active()) return;
    pinMode(_clk, OUTPUT); pinMode(_dio, OUTPUT);
    digitalWrite(_clk, HIGH); digitalWrite(_dio, HIGH);
    start(); writeByte(0x88 | (brightness & 0x07)); stop();
    showNumber(0);
  }}
  void showNumber(long val) {{
    if (!active()) return;
    uint8_t buf[6] = {{ 0, 0, 0, 0, 0, 0 }};
    bool neg = val < 0;
    if (neg) val = -val;
    if (val > 999999L) val = 999999L;
    if (val == 0) {{
      buf[5] = SEG_DIGITS[0];
    }} else {{
      int idx = 5;
      while (val > 0 && idx >= 0) {{ buf[idx--] = SEG_DIGITS[val % 10]; val /= 10; }}
      if (neg && idx >= 0) buf[idx] = 0x40;
    }}
    uint8_t out[6] = {{ buf[2], buf[1], buf[0], buf[5], buf[4], buf[3] }};
    start(); writeByte(0x40); stop();
    start(); writeByte(0xC0);
    for (int i = 0; i < 6; i++) writeByte(out[i]);
    stop();
  }}
}};

TM1637_6D disp1, disp2;
int d1Dio = {plan['d1_dio']}, d1Clk = {plan['d1_clk']};
int d2Dio = {plan['d2_dio']}, d2Clk = {plan['d2_clk']};
long curD1 = -9999999L, curD2 = -9999999L;

unsigned long tUltimaTelem = 0;
unsigned long tUltimoData = 0;
bool ledsDirty = true;
char rxBuf[220];
uint8_t rxLen = 0;

int parsePinStr(const char* s) {{
  if (!s) return -1;
  while (*s == ' ') s++;
  if ((s[0] == 'A' || s[0] == 'a') && s[1] >= '0' && s[1] <= '5') {{
    static const int aMap[6] = {{A0, A1, A2, A3, A4, A5}};
    return aMap[s[1] - '0'];
  }}
  if (s[0] >= '0' && s[0] <= '9') return atoi(s);
  return -1;
}}

uint32_t getColorById(uint8_t id) {{
  switch (id) {{
    case 2:  return tira.Color(255, 0, 0);     // Rojo
    case 3:  return tira.Color(0, 80, 255);    // Azul
    case 4:  return tira.Color(255, 200, 0);   // Amarillo
    case 5:  return tira.Color(0, 220, 255);   // Cian
    case 6:  return tira.Color(220, 220, 220); // Blanco
    case 7:  return tira.Color(255, 90, 0);    // Naranja
    case 1:
    default: return tira.Color(0, 220, 0);     // Verde
  }}
}}

void asegurarWsPin(int newPin) {{
  if (newPin < 0) return;
  if (!wsEnabled || newPin != pinWs2812) {{
    pinWs2812 = newPin;
    wsEnabled = true;
    tira.setPin(pinWs2812);
    tira.begin();
    tira.setBrightness(170);
  }}
}}

void asegurarWsExtra(int slot, int newPin) {{
  if (slot < 0 || slot >= 3 || newPin < 0) return;
  if (tiraExtra[slot] == nullptr) {{
    pinWsExtra[slot] = newPin;
    tiraExtra[slot] = new Adafruit_NeoPixel(MAX_EXTRA_WS_LEDS, newPin, NEO_GRB + NEO_KHZ800);
    tiraExtra[slot]->begin();
    tiraExtra[slot]->setBrightness(170);
    tiraExtra[slot]->clear();
    tiraExtra[slot]->show();
  }} else if (pinWsExtra[slot] != newPin) {{
    pinWsExtra[slot] = newPin;
    tiraExtra[slot]->setPin(newPin);
    tiraExtra[slot]->begin();
    tiraExtra[slot]->show();
  }}
}}

void refrescarWsExtra(int slot) {{
  if (slot < 0 || slot >= 3 || tiraExtra[slot] == nullptr) return;
  int cnt = barraExtra[slot];
  for (int i = 0; i < MAX_EXTRA_WS_LEDS; i++) {{
    tiraExtra[slot]->setPixelColor(i, (cnt >= 0 && i < cnt) ? tira.Color(0, 180, 0) : 0);
  }}
  tiraExtra[slot]->show();
}}

void refrescarWs2812() {{
  if (!wsEnabled) {{
    ledsDirty = false;
    return;
  }}
  uint32_t cols[MAX_WS_LEDS];
  for (int i = 0; i < MAX_WS_LEDS; i++) cols[i] = 0;

  bool claimed[MAX_WS_LEDS] = {{false}};
  bool hayLink = (tUltimaTelem > 0) && ((millis() - tUltimaTelem) < 4000UL);
  if (hayLink) {{
    if (barraLedsCount >= 0) {{
      for (int i = 0; i < barraLedsCount && i < MAX_WS_LEDS; i++) {{
        cols[i] = tira.Color(0, 180, 0);
      }}
    }}
    for (int ch = 0; ch < MAX_B_CH; ch++) {{
      if (bModo[ch] == 2 && bWsIdx[ch] < MAX_WS_LEDS) {{
        uint8_t phys = bWsIdx[ch];
        claimed[phys] = true;
        cols[phys] = (bVal[ch] > 0) ? getColorById(bWsCol[ch]) : 0;
      }}
    }}
  }}

  bool btnOwned[MAX_WS_LEDS] = {{false}};
  for (int i = 0; i < NUM_BTNS_REAL && i < NUM_BTN_SLOTS; i++) {{
    int8_t ledIdx = btnLedIdx[i];
    if (ledIdx >= 0 && ledIdx < MAX_WS_LEDS && !claimed[ledIdx]) {{
      if (!btnOwned[ledIdx]) {{
        cols[ledIdx] = 0;
        btnOwned[ledIdx] = true;
      }}
      bool active = btnLedInv[i] ? (btnEstable[i] == HIGH) : (btnEstable[i] == LOW);
      if (active) {{
        cols[ledIdx] = getColorById(btnLedCol[i]);
      }}
    }}
  }}

  for (int i = 0; i < MAX_WS_LEDS; i++) {{
    tira.setPixelColor(i, cols[i]);
  }}
  tira.show();
  ledsDirty = false;
}}

void aplicarCfgPar(const char* key, const char* val) {{
  if (strcmp(key, "L1") == 0) {{
    int p = parsePinStr(val);
    if (p >= 0) {{ asegurarWsPin(p); ledsDirty = true; }}
    return;
  }}
  if (key[0] == 'L' && key[1] >= '2' && key[1] <= '4' && key[2] == '\\0') {{
    int p = parsePinStr(val);
    if (p >= 0) asegurarWsExtra(key[1] - '2', p);
    return;
  }}
  if (key[0] == 'B') {{
    int ch = atoi(key + 1) - 1;
    if (ch < 0 || ch >= MAX_B_CH) return;
    char tmp[32];
    strncpy(tmp, val, sizeof(tmp) - 1);
    tmp[sizeof(tmp) - 1] = '\\0';
    if (strchr(tmp, ',') != nullptr) {{
      char* p1 = strtok(tmp, ",");
      char* p2 = strtok(nullptr, ",");
      char* p3 = strtok(nullptr, ",");
      int p = parsePinStr(p1);
      if (p >= 0) asegurarWsPin(p);
      if (p2) {{
        int ln = atoi(p2);
        if (ln >= 1 && ln <= MAX_WS_LEDS) bWsIdx[ch] = (uint8_t)(ln - 1);
      }}
      if (p3) {{
        int c = atoi(p3);
        if (c >= 1 && c <= 7) bWsCol[ch] = (uint8_t)c;
      }}
      bModo[ch] = 2;
      ledsDirty = true;
    }} else {{
      int p = parsePinStr(tmp);
      if (p >= 0) {{
        bModo[ch] = 1;
        bDigPin[ch] = p;
        pinMode(p, OUTPUT);
        digitalWrite(p, bVal[ch] > 0 ? HIGH : LOW);
      }}
    }}
    return;
  }}
  if (key[0] == 'S' && key[1] >= '1' && key[1] <= '4' && key[2] == '\\0') {{
    int idx = key[1] - '1';
    int p = parsePinStr(val);
    if (p >= 0 && p != pinServos[idx]) {{
      pinServos[idx] = p;
      {"servos[idx].detach(); servos[idx].attach(pinServos[idx]);" if use_servo else ""}
      curAng[idx] = -1;
    }}
    return;
  }}
  if (key[0] == 'M' && key[1] >= '1' && key[1] <= '4' && key[2] == '\\0') {{
    int idx = key[1] - '1';
    char tmp[24];
    strncpy(tmp, val, sizeof(tmp) - 1);
    tmp[sizeof(tmp) - 1] = '\\0';
    char* p1 = strtok(tmp, ",");
    char* p2 = p1 ? strtok(nullptr, ",") : nullptr;
    char* p3 = p2 ? strtok(nullptr, ",") : nullptr;
    int ena = parsePinStr(p1);
    int in1 = p2 ? parsePinStr(p2) : -1;
    int in2 = p3 ? parsePinStr(p3) : -1;
    if (ena >= 0) configurarMotor(idx, ena, in1, in2);
    return;
  }}
  if (strcmp(key, "D1") == 0 || strcmp(key, "D2") == 0) {{
    char tmp[24];
    strncpy(tmp, val, sizeof(tmp) - 1);
    tmp[sizeof(tmp) - 1] = '\\0';
    char* p1 = strtok(tmp, ",");
    char* p2 = strtok(nullptr, ",");
    int dio = parsePinStr(p1);
    int clk = parsePinStr(p2);
    if (dio >= 0 && clk >= 0) {{
      if (key[1] == '1') {{ disp1.setPins(dio, clk); curD1 = -9999999L; }}
      else {{ disp2.setPins(dio, clk); curD2 = -9999999L; }}
    }}
  }}
}}

void aplicarValorCanal(const char* key, long v) {{
  if (strcmp(key, "L1") == 0) {{
    int cnt = constrain((int)v, 0, MAX_WS_LEDS);
    if (cnt != barraLedsCount) {{ barraLedsCount = cnt; ledsDirty = true; }}
    return;
  }}
  if (key[0] == 'L' && key[1] >= '2' && key[1] <= '4' && key[2] == '\\0') {{
    int slot = key[1] - '2';
    if (tiraExtra[slot] == nullptr && pinWsExtra[slot] >= 0) asegurarWsExtra(slot, pinWsExtra[slot]);
    int cnt = constrain((int)v, 0, MAX_EXTRA_WS_LEDS);
    if (cnt != barraExtra[slot]) {{ barraExtra[slot] = cnt; refrescarWsExtra(slot); }}
    return;
  }}
  if (key[0] == 'B') {{
    int ch = atoi(key + 1) - 1;
    if (ch < 0 || ch >= MAX_B_CH) return;
    uint8_t nv = (v > 0) ? 1 : 0;
    if (bModo[ch] == 0 && wsEnabled) {{
      bModo[ch] = 2; // Si llega B<n> y hay tira WS2812 activa, usar LED n por defecto
      ledsDirty = true;
    }}
    if (bVal[ch] != nv) {{
      bVal[ch] = nv;
      if (bModo[ch] == 1 && bDigPin[ch] >= 0) {{
        digitalWrite(bDigPin[ch], nv ? HIGH : LOW);
      }} else if (bModo[ch] == 2) {{
        ledsDirty = true;
      }}
    }}
    return;
  }}
  if (key[0] == 'S' && key[1] >= '1' && key[1] <= '4' && key[2] == '\\0') {{
    int idx = key[1] - '1';
    if (pinServos[idx] >= 0) {{
      int ang = constrain((int)v, 0, 180);
      if (ang != curAng[idx]) {{ {"servos[idx].write(ang);" if use_servo else ""} curAng[idx] = ang; }}
    }}
    return;
  }}
  if (key[0] == 'M' && key[1] >= '1' && key[1] <= '4' && key[2] == '\\0') {{
    int idx = key[1] - '1';
    escribirMotor(idx, (int)v);
    return;
  }}
  if (strcmp(key, "D1") == 0 && disp1.active()) {{
    if (v != curD1) {{ disp1.showNumber(v); curD1 = v; }}
    return;
  }}
  if (strcmp(key, "D2") == 0 && disp2.active()) {{
    if (v != curD2) {{ disp2.showNumber(v); curD2 = v; }}
    return;
  }}
}}

void enviarEstadoBotones() {{
  if (!Serial || Serial.availableForWrite() < 48) return;
  for (int i = 0; i < NUM_BTNS_REAL; i++) {{
    Serial.print("BTN:");
    Serial.print(i + 1);
    Serial.print(":");
    Serial.println(btnEstable[i] == LOW ? 1 : 0);
  }}
}}

void procesarLineaSerial(char* line) {{
  if (strcmp(line, "QBTN") == 0) {{
    enviarEstadoBotones();
    return;
  }}
  if (strncmp(line, "BLED:", 5) == 0) {{
    for (int i = 0; i < NUM_BTN_SLOTS; i++) {{
      btnLedIdx[i] = -1;
      btnLedCol[i] = 2;
      btnLedInv[i] = 0;
    }}
    char* savePtr = nullptr;
    char* pair = strtok_r(line + 5, ";", &savePtr);
    while (pair != nullptr) {{
      char* eq = strchr(pair, '=');
      if (eq) {{
        *eq = '\\0';
        int btnIdx = atoi(pair) - 1;
        if (btnIdx >= 0 && btnIdx < NUM_BTN_SLOTS) {{
          char tmp[24];
          strncpy(tmp, eq + 1, sizeof(tmp) - 1);
          tmp[sizeof(tmp) - 1] = '\\0';
          char* sp = nullptr;
          char* p1 = strtok_r(tmp, ",", &sp);
          char* p2 = strtok_r(nullptr, ",", &sp);
          char* p3 = strtok_r(nullptr, ",", &sp);
          int ledIdx = p1 ? (atoi(p1) - 1) : -1;
          int colId  = p2 ? atoi(p2) : 2;
          int inv    = p3 ? atoi(p3) : 0;
          if (ledIdx >= 0 && ledIdx < MAX_WS_LEDS) {{
            btnLedIdx[btnIdx] = (int8_t)ledIdx;
            btnLedCol[btnIdx] = (uint8_t)((colId >= 1 && colId <= 7) ? colId : 2);
            btnLedInv[btnIdx] = (uint8_t)(inv ? 1 : 0);
          }}
        }}
      }}
      pair = strtok_r(nullptr, ";", &savePtr);
    }}
    ledsDirty = true;
    refrescarWs2812();
    return;
  }}
  if (strncmp(line, "BMODE:", 6) == 0) {{
    for (int i = 0; i < NUM_BTN_SLOTS; i++) btnHidMode[i] = 0;
    char* savePtr = nullptr;
    char* pair = strtok_r(line + 6, ";", &savePtr);
    bool changed = false;
    while (pair != nullptr) {{
      char* eq = strchr(pair, '=');
      if (eq) {{
        *eq = '\\0';
        int idx = atoi(pair) - 1;
        int m = atoi(eq + 1);
        if (idx >= 0 && idx < NUM_BTNS_REAL && m >= 0 && m <= 2) {{
          btnHidMode[idx] = (uint8_t)m;
          if (m != 0) {{
            btnHidPulseEnd[idx] = 0;
            {"Joystick.setButton(idx, 0);" if use_hid else ""}
            changed = true;
          }}
        }}
      }}
      pair = strtok_r(nullptr, ";", &savePtr);
    }}
    {"if (changed) Joystick.sendState();" if use_hid else ""}
    return;
  }}
  if (strncmp(line, "HPULSE:", 7) == 0) {{
    int idx = atoi(line + 7) - 1;
    if (idx >= 0 && idx < NUM_BTNS_REAL) {{
      {"Joystick.setButton(idx, 1); btnHidPulseEnd[idx] = millis() + 70UL; Joystick.sendState();" if use_hid else ""}
    }}
    return;
  }}
  if (strncmp(line, "CAL:", 4) == 0) {{
    char* cmd = line + 4;
    if (strncmp(cmd, "SET:", 4) == 0) {{
      char* savePtr = nullptr;
      char* p0 = strtok_r(cmd + 4, ",", &savePtr);
      char* p1 = strtok_r(nullptr, ",", &savePtr);
      char* p2 = strtok_r(nullptr, ",", &savePtr);
      char* p3 = strtok_r(nullptr, ",", &savePtr);
      if (p0 && p1 && p2) {{
        int idx = atoi(p0);
        int mn  = constrain(atoi(p1), 0, 1023);
        int mx  = constrain(atoi(p2), 0, 1023);
        int inv = (p3 && atoi(p3) != 0) ? 1 : 0;
        if (idx >= 0 && idx < 6 && mn != mx) {{
          axisCal.magic = AXIS_CAL_MAGIC;
          axisCal.minVal[idx] = (int16_t)mn;
          axisCal.maxVal[idx] = (int16_t)mx;
          axisCal.invert[idx] = (uint8_t)inv;
          lastAxis[idx] = -100;
          if (Serial) {{
            Serial.print("CAL:OK:");
            Serial.print(idx); Serial.print(",");
            Serial.print(mn); Serial.print(",");
            Serial.print(mx); Serial.print(",");
            Serial.println(inv);
          }}
        }}
      }}
      return;
    }}
    if (strcmp(cmd, "SAVE") == 0) {{
      axisCal.magic = AXIS_CAL_MAGIC;
      EEPROM.put(0, axisCal);
      if (Serial) Serial.println("CAL:SAVED");
      return;
    }}
    if (strcmp(cmd, "RESET") == 0) {{
      resetearCalibracionEjes(true);
      for (int i = 0; i < 6; i++) lastAxis[i] = -100;
      if (Serial) Serial.println("CAL:RESET_OK");
      enviarCalibracionEjes();
      return;
    }}
    if (strcmp(cmd, "GET") == 0) {{
      tUltimaTelem = 0;
      enviarCalibracionEjes();
      return;
    }}
    return;
  }}
  if (strncmp(line, "CFG:", 4) == 0) {{
    char* savePtr = nullptr;
    char* pair = strtok_r(line + 4, ";", &savePtr);
    while (pair != nullptr) {{
      char* eq = strchr(pair, '=');
      if (eq) {{ *eq = '\\0'; aplicarCfgPar(pair, eq + 1); }}
      pair = strtok_r(nullptr, ";", &savePtr);
    }}
    tUltimaTelem = millis();
    ledsDirty = true;
    enviarEstadoBotones();
    return;
  }}

  bool anyOk = false;
  char* savePtr = nullptr;
  char* pair = strtok_r(line, ";", &savePtr);
  while (pair != nullptr) {{
    char* eq = strchr(pair, '=');
    if (eq) {{
      *eq = '\\0';
      aplicarValorCanal(pair, atol(eq + 1));
      anyOk = true;
    }}
    pair = strtok_r(nullptr, ";", &savePtr);
  }}
  if (anyOk) tUltimaTelem = millis();
}}

void leerSerialNoBloqueante() {{
  while (Serial.available() > 0) {{
    char c = (char)Serial.read();
    if (c == '\\n' || c == '\\r') {{
      if (rxLen > 0) {{
        rxBuf[rxLen] = '\\0';
        procesarLineaSerial(rxBuf);
        rxLen = 0;
      }}
    }} else if (rxLen < sizeof(rxBuf) - 1) {{
      rxBuf[rxLen++] = c;
    }}
  }}
}}

void setup() {{
  Serial.begin(115200);
  cargarCalibracionEjes();
  unsigned long ahora = millis();

  // Inicializar entradas (LEDs WS2812 desincronizados por defecto)
  for (int i = 0; i < NUM_BTN_SLOTS; i++) {{
    btnLedIdx[i] = -1;
    btnLedCol[i] = 2;
    btnLedInv[i] = 0;
  }}
  for (int i = 0; i < NUM_BTNS_REAL; i++) {{
    if (pinBotones[i] >= 0) {{
      pinMode(pinBotones[i], INPUT_PULLUP);
      int r = digitalRead(pinBotones[i]);
      btnEstable[i] = r;
      btnUltima[i] = r;
      btnTCambio[i] = ahora;
    }} else {{
      btnEstable[i] = HIGH;
      btnUltima[i] = HIGH;
    }}
  }}
  for (int i = 0; i < 6; i++) {{
    if (pinEncA[i] >= 0 && pinEncB[i] >= 0) {{
      pinMode(pinEncA[i], INPUT_PULLUP);
      pinMode(pinEncB[i], INPUT_PULLUP);
      lastEncState[i] = (digitalRead(pinEncA[i]) << 1) | digitalRead(pinEncB[i]);
    }}
  }}

  // Inicializar salidas preconfiguradas
  if (wsEnabled && pinWs2812 >= 0) {{
    tira.setPin(pinWs2812);
    tira.begin();
    tira.setBrightness(170);
    tira.clear();
    tira.show();
  }}
  for (int s = 0; s < 3; s++) {{
    if (pinWsExtra[s] >= 0) asegurarWsExtra(s, pinWsExtra[s]);
  }}
  for (int ch = 0; ch < MAX_B_CH; ch++) {{
    if (bModo[ch] == 1 && bDigPin[ch] >= 0) {{
      pinMode(bDigPin[ch], OUTPUT);
      digitalWrite(bDigPin[ch], LOW);
    }}
  }}
  for (int i = 0; i < 4; i++) {{
    if (pinServos[i] >= 0) {{ {"servos[i].attach(pinServos[i]); servos[i].write(90);" if use_servo else ""} }}
  }}
  {motor_pwm_freq_block}
  for (int i = 0; i < 4; i++) {{
    if (pinMotorEna[i] >= 0) configurarMotor(i, pinMotorEna[i], pinMotorIn1[i], pinMotorIn2[i]);
  }}
  if (d1Dio >= 0 && d1Clk >= 0) disp1.setPins(d1Dio, d1Clk);
  if (d2Dio >= 0 && d2Clk >= 0) disp2.setPins(d2Dio, d2Clk);

  {"Joystick.begin(false);" if use_hid else ""}
  {"if ( true ) { Joystick.setXAxisRange(0, 1023); Joystick.setYAxisRange(0, 1023); Joystick.setRxAxisRange(0, 1023); Joystick.setRyAxisRange(0, 1023); if (NUM_SLIDERS_ENVIO > 4) { Joystick.setZAxisRange(0, 1023); Joystick.setRzAxisRange(0, 1023); } for (int i = 0; i < NUM_BTNS_REAL; i++) Joystick.setButton(i, btnEstable[i] == LOW ? 1 : 0); Joystick.sendState(); }" if use_hid else ""}

  refrescarWs2812();
}}

void loop() {{
  unsigned long ahora = millis();
  bool hidDirty = false;

  leerSerialNoBloqueante();

  // 1. Ejes analógicos (raw para DATA:, calibrado EEPROM para USB HID Windows)
  int s[6] = {{0, 0, 0, 0, 0, 0}};
  int sCal[6] = {{0, 0, 0, 0, 0, 0}};
  for (int i = 0; i < 6; i++) {{
    if (pinSliders[i] >= 0) {{
      s[i] = analogRead(pinSliders[i]);
      sCal[i] = aplicarCalibracionEje(i, s[i]);
      if (abs(sCal[i] - lastAxis[i]) >= 2 || (sCal[i] == 0 && lastAxis[i] != 0) || (sCal[i] == 1023 && lastAxis[i] != 1023)) {{
        lastAxis[i] = sCal[i];
        hidDirty = true;
      }}
    }}
  }}
  {"if (hidDirty) { Joystick.setXAxis(sCal[0]); Joystick.setYAxis(sCal[1]); Joystick.setRxAxis(sCal[2]); Joystick.setRyAxis(sCal[3]); if (NUM_SLIDERS_ENVIO > 4) { Joystick.setZAxis(sCal[4]); Joystick.setRzAxis(sCal[5]); } }" if use_hid else ""}

  // 2. Botones digitales con antirrebote
  for (int i = 0; i < NUM_BTNS_REAL; i++) {{
    if (btnHidPulseEnd[i] > 0 && ahora >= btnHidPulseEnd[i]) {{
      {"Joystick.setButton(i, 0);" if use_hid else ""}
      btnHidPulseEnd[i] = 0;
      hidDirty = true;
    }}
    if (pinBotones[i] < 0) continue;
    int r = digitalRead(pinBotones[i]);
    if (r != btnUltima[i]) {{
      btnUltima[i] = r;
      btnTCambio[i] = ahora;
    }}
    if ((ahora - btnTCambio[i]) >= REBOTE_MS && r != btnEstable[i]) {{
      btnEstable[i] = r;
      if (btnHidMode[i] == 0) {{
        {"Joystick.setButton(i, r == LOW ? 1 : 0);" if use_hid else ""}
        hidDirty = true;
      }} else if (btnHidMode[i] == 1) {{
        {"Joystick.setButton(i, 1);" if use_hid else ""}
        btnHidPulseEnd[i] = ahora + 70UL;
        hidDirty = true;
      }}
      ledsDirty = true;
      if (Serial && Serial.availableForWrite() >= 24) {{
        Serial.print("BTN:");
        Serial.print(i + 1);
        Serial.print(":");
        Serial.println(r == LOW ? 1 : 0);
      }}
    }}
  }}

  // 3. Encoders rotativos (pulso HID no bloqueante de 25ms)
  for (int i = 0; i < 6; i++) {{
    if (encPulseBtn[i] >= 0 && ahora >= encPulseEnd[i]) {{
      {"Joystick.setButton(encPulseBtn[i], 0);" if use_hid else ""}
      encPulseBtn[i] = -1;
      hidDirty = true;
    }}
    if (pinEncA[i] < 0 || pinEncB[i] < 0) continue;
    int st = (digitalRead(pinEncA[i]) << 1) | digitalRead(pinEncB[i]);
    if (st != lastEncState[i]) {{
      int sum = (lastEncState[i] << 2) | st;
      int pulseTarget = -1;
      if (sum == 0b1101 || sum == 0b0100 || sum == 0b0010 || sum == 0b1011) {{
        if (encPos[i] < 250) encPos[i] += 2;
        pulseTarget = ENC_BTN_BASE + (i * 2);
      }} else if (sum == 0b1110 || sum == 0b0111 || sum == 0b0001 || sum == 0b1000) {{
        if (encPos[i] > 0) encPos[i] -= 2;
        pulseTarget = ENC_BTN_BASE + (i * 2) + 1;
      }}
      if (pulseTarget >= 0) {{
        if (encPulseBtn[i] >= 0 && encPulseBtn[i] != pulseTarget) {{
          {"Joystick.setButton(encPulseBtn[i], 0);" if use_hid else ""}
        }}
        {"Joystick.setButton(pulseTarget, 1);" if use_hid else ""}
        encPulseBtn[i] = pulseTarget;
        encPulseEnd[i] = ahora + 25UL;
        hidDirty = true;
      }}
      lastEncState[i] = st;
    }}
  }}

  {"static unsigned long tUltimoHid = 0; static bool hidPending = false; if (hidDirty) hidPending = true; if (hidPending && (ahora - tUltimoHid >= 10UL)) { tUltimoHid = ahora; hidPending = false; Joystick.sendState(); }" if use_hid else ""}

  if (ledsDirty) {{
    refrescarWs2812();
  }}

  // Seguridad ventilador/motor: apagar si se pierde la telemetría (> 8s sin paquetes)
  if (tUltimaTelem > 0 && (ahora - tUltimaTelem) > 8000UL) {{
    for (int i = 0; i < 4; i++) escribirMotor(i, 0);
  }}

  // Enviar trama DATA: para la pestaña Calibración cuando Multi-Arduino no está transmitiendo telemetría
  bool hayLink = (tUltimaTelem > 0) && ((ahora - tUltimaTelem) < 4000UL);
  if (!hayLink && (ahora - tUltimoData >= 30UL) && Serial && Serial.availableForWrite() >= 16) {{
    tUltimoData = ahora;
    Serial.print("DATA:");
    for (int i = 0; i < NUM_SLIDERS_ENVIO; i++) {{
      Serial.print(s[i]); Serial.print(",");
    }}
    int nSendBtns = (NUM_BTNS_REAL >= 6) ? NUM_BTNS_REAL : 6;
    for (int i = 0; i < nSendBtns; i++) {{
      int bv = (i < NUM_BTNS_REAL && btnEstable[i] == LOW) ? 1 : 0;
      Serial.print(bv); Serial.print(",");
    }}
    for (int i = 0; i < 6; i++) {{
      Serial.print(encPos[i]);
      if (i < 5) Serial.print(",");
    }}
    Serial.println();
  }}
}}
"""
    with open(target_ino, "w", encoding="utf-8") as f:
        f.write(code)
    return target_ino


def prepare_universal_board_sketch(
    fqbn: str,
    elementos_circuito_ui: list | None = None,
    extra_btn_pins: str = "",
    telemetry_channels: list[dict] | None = None,
) -> str:
    """Prepara automáticamente el firmware universal correspondiente al Modelo de Placa elegido."""
    if fqbn.startswith("esp32:"):
        return prepare_sketch_folder(
            "Telemetría SP2 — Mapa Navegación TFT (ESP32-WROOM-32D + GC9A01)",
            elementos_circuito_ui or [],
            extra_btn_pins=extra_btn_pins,
            telemetry_channels=telemetry_channels,
            fqbn=fqbn,
        )
    return prepare_sketch_folder(
        "Button Box — Dinámico (según 'Diseñar circuito')",
        elementos_circuito_ui or [],
        extra_btn_pins=extra_btn_pins,
        telemetry_channels=telemetry_channels,
        fqbn=fqbn,
    )


def prepare_sketch_folder(
    preset_name: str,
    elementos_circuito_ui: list,
    extra_btn_pins: str = "",
    telemetry_channels: list[dict] | None = None,
    fqbn: str = "arduino:avr:leonardo",
) -> str:
    """Prepara una carpeta de sketch compilable en el directorio escribible de datos."""
    preset = get_preset_info(preset_name)
    build_root = os.path.join(get_data_dir(), "build_sketches")

    # Si Multi-Arduino tiene configurada una pantalla TFT dedicada, usar su sketch nativo
    if telemetry_channels:
        plan_chk = build_combined_io_plan(elementos_circuito_ui, extra_btn_pins, telemetry_channels, fqbn)
        if plan_chk["special_tft_mode"] == "tft_round":
            preset = FIRMWARE_PRESETS['Telemetría SP2 — Pantalla TFT Redonda 1.28" (GC9A01)']
        elif plan_chk["special_tft_mode"] == "tft_esp32_map":
            preset = FIRMWARE_PRESETS["Telemetría SP2 — Mapa Navegación TFT (ESP32-WROOM-32D + GC9A01)"]

    if preset["mode"] == "designer_profile":
        elems = load_circuit_profile_elements(preset["profile"])
        sketch_dir = os.path.join(build_root, "firmware_unificado_io")
        generate_combined_arduino_ino(sketch_dir, elems, extra_btn_pins, telemetry_channels, fqbn)
        return sketch_dir

    if preset["mode"] == "dynamic_buttonbox":
        sketch_dir = os.path.join(build_root, "firmware_unificado_io")
        generate_combined_arduino_ino(sketch_dir, elementos_circuito_ui, extra_btn_pins, telemetry_channels, fqbn)
        return sketch_dir

    src_ino = get_resource_path(*preset["path"])
    if not os.path.isfile(src_ino):
        raise FileNotFoundError(f"No se encontró el sketch: {src_ino}")

    sketch_name = os.path.splitext(os.path.basename(src_ino))[0]
    sketch_dir = os.path.join(build_root, sketch_name)
    os.makedirs(sketch_dir, exist_ok=True)
    shutil.copy2(src_ino, os.path.join(sketch_dir, f"{sketch_name}.ino"))

    src_dir = os.path.dirname(src_ino)
    for fname in os.listdir(src_dir):
        if fname.lower().endswith((".h", ".hpp", ".c", ".cpp")):
            shutil.copy2(os.path.join(src_dir, fname), os.path.join(sketch_dir, fname))

    if sketch_name == "TFT_ESP32_Mapa":
        try:
            from app.map_exporter import generate_map_header

            generate_map_header(os.path.join(sketch_dir, "map_data.h"))
        except Exception:
            pass
        plan_aux = build_combined_io_plan(elementos_circuito_ui, extra_btn_pins, telemetry_channels, fqbn)
        s_pins_aux = [
            p if str(p).lstrip("-").isdigit() else "-1"
            for p in plan_aux.get("servo_pins", ["-1", "-1", "-1", "-1"])[:4]
        ]
        while len(s_pins_aux) < 4:
            s_pins_aux.append("-1")
        m1_p = plan_aux["motor_pin"] if str(plan_aux["motor_pin"]).lstrip("-").isdigit() else "-1"
        m_list_aux = plan_aux.get("motor_pins", [("-1", "-1", "-1")] * 4)[:4]
        while len(m_list_aux) < 4:
            m_list_aux.append(("-1", "-1", "-1"))
        m_ena_aux = ", ".join(p[0] if str(p[0]).lstrip("-").isdigit() else "-1" for p in m_list_aux)
        m_in1_aux = ", ".join(p[1] if str(p[1]).lstrip("-").isdigit() else "-1" for p in m_list_aux)
        m_in2_aux = ", ".join(p[2] if str(p[2]).lstrip("-").isdigit() else "-1" for p in m_list_aux)
        ws_p = (
            plan_aux["ws_pin"]
            if (plan_aux.get("ws_enabled") and str(plan_aux.get("ws_pin", "")).lstrip("-").isdigit())
            else "-1"
        )
        btn_nums = [p for _, p in plan_aux["botones"] if p.isdigit()]
        btn_cnt = len(btn_nums)
        btn_arr = ", ".join(btn_nums) if btn_nums else "-1"
        aux_h = (
            "#pragma once\n"
            f"#define AUX_DEFAULT_S1_PIN {s_pins_aux[0]}\n"
            f"#define AUX_DEFAULT_S2_PIN {s_pins_aux[1]}\n"
            f"#define AUX_DEFAULT_S3_PIN {s_pins_aux[2]}\n"
            f"#define AUX_DEFAULT_S4_PIN {s_pins_aux[3]}\n"
            f"#define AUX_DEFAULT_M1_PIN {m1_p}\n"
            f"#define AUX_DEFAULT_M_ENA_ARR {m_ena_aux}\n"
            f"#define AUX_DEFAULT_M_IN1_ARR {m_in1_aux}\n"
            f"#define AUX_DEFAULT_M_IN2_ARR {m_in2_aux}\n"
            f"#define AUX_DEFAULT_WS_PIN {ws_p}\n"
            f"#define AUX_EXTRA_BTN_COUNT {btn_cnt}\n"
            f"#define AUX_EXTRA_BTN_PINS {btn_arr}\n"
        )
        with open(os.path.join(sketch_dir, "aux_io_config.h"), "w", encoding="utf-8") as fh:
            fh.write(aux_h)

    return sketch_dir


def compile_and_upload(sketch_dir: str, fqbn: str, port: str, log_cb: Callable[[str], None]) -> bool:
    """Compila y graba el sketch en la placa Arduino usando arduino-cli."""
    cli = get_arduino_cli_path()
    cmd_compile = [cli, "compile", "--fqbn", fqbn]

    for lib_dir in [get_bundled_libs_dir(), get_resource_path("arduino_libraries")]:
        if os.path.isdir(lib_dir):
            cmd_compile.extend(["--libraries", lib_dir])

    cmd_compile.append(sketch_dir)

    log_cb(f"Compilando ({fqbn})…")
    res_c = subprocess.run(cmd_compile, capture_output=True, text=True, creationflags=_creation_flags())
    if res_c.stdout.strip():
        log_cb(res_c.stdout.strip())
    if res_c.returncode != 0:
        log_cb(f"❌ Error de compilación:\n{res_c.stderr or res_c.stdout}")
        return False

    upload_fqbn = fqbn
    if "esp32s3" in fqbn and "UploadMode=cdc" in fqbn:
        port_u = (port or "").strip().upper()
        for p in serial.tools.list_ports.comports():
            if (p.device or "").strip().upper() == port_u:
                hwid_u = (getattr(p, "hwid", "") or "").upper()
                is_tinyusb_composite = ("MI_" in hwid_u) or (":X.1" in hwid_u) or (":X.2" in hwid_u)
                if getattr(p, "pid", None) == 0x1001 and not is_tinyusb_composite:
                    upload_fqbn = fqbn.replace("UploadMode=cdc", "UploadMode=default")
                break

    log_cb(f"Subiendo firmware a {port}…")
    cmd_upload = [cli, "upload", "-p", port, "--fqbn", upload_fqbn, sketch_dir]
    res_u = subprocess.run(cmd_upload, capture_output=True, text=True, creationflags=_creation_flags())
    if res_u.stdout.strip():
        log_cb(res_u.stdout.strip())
    if res_u.returncode == 0:
        log_cb("✅ ¡Firmware grabado con éxito!")
        return True

    log_cb(f"❌ Error al subir al puerto {port}:\n{res_u.stderr or res_u.stdout}")
    return False

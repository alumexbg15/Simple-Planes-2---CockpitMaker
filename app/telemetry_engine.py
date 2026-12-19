"""Motor de telemetría UDP (SimplePlanes 2) y gestión multi-Arduino por puerto serie."""

import copy
import ctypes
import json
import math
import os
import socket
import struct
import threading
import time

import serial
import serial.tools.list_ports

from app.paths import get_data_dir

UDP_IP = "127.0.0.1"
UDP_PORT = 5555
UDP_CAM_PORT = 5556
UDP_CMD_PORT = 5557
BAUDRATE = 115200

# Variables de telemetría: nombre -> (indice_udp | (indice_udp, tipo, subindice), multiplicador)
TELEMETRY_VARS = {
    "Velocidad (km/h)": (3, 3.6),
    "Velocidad (nudos)": (3, 1.94384),
    "Velocidad (mph)": (3, 2.23694),
    "Velocidad (m/s)": (3, 1.0),
    "Viento Frontal — Vel.+Dir. (km/h)": ((3, "wind_dir", 0), 3.6),
    "Viento Derecha — Vel.+Dir. (km/h)": ((3, "wind_dir", 90), 3.6),
    "Viento Trasero — Vel.+Dir. (km/h)": ((3, "wind_dir", 180), 3.6),
    "Viento Izquierda — Vel.+Dir. (km/h)": ((3, "wind_dir", -90), 3.6),
    "Velocidad Verdadera TAS (km/h)": (39, 3.6),
    "Ground Speed (km/h)": (49, 3.6),
    "Número de Mach": (40, 1.0),
    "Altitud AGL (m)": (41, 1.0),
    "Altitud MSL (m)": (4, 1.0),
    "Velocidad Vertical (m/s)": (42, 1.0),
    "Pitch (°)": (5, 1.0),
    "Roll (°)": (6, 1.0),
    "Heading (°)": (7, 1.0),
    "Fuerza G": (8, 1.0),
    "Ángulo de Ataque (°)": (9, 1.0),
    "Ángulo de Resbalamiento (°)": (10, 1.0),
    "Posición Global X / Longitud (m)": (47, 1.0),
    "Posición Global Z / Latitud (m)": (48, 1.0),
    "Posición Local X (m)": ((11, "csv", 0), 1.0),
    "Posición Local Y (m)": ((11, "csv", 1), 1.0),
    "Posición Local Z (m)": ((11, "csv", 2), 1.0),
    "Pitch Rate (°/s)": ((16, "csv", 0), 1.0),
    "Roll Rate (°/s)": ((16, "csv", 1), 1.0),
    "Yaw Rate (°/s)": ((16, "csv", 2), 1.0),
    "Acelerador (%)": (17, 100.0),
    "Input Pitch": (18, 1.0),
    "Input Roll": (19, 1.0),
    "Input Yaw": (20, 1.0),
    "Freno (%)": (21, 100.0),
    "Flaps (%)": (22, 100.0),
    "Trim": (23, 1.0),
    "Grupo Activación AG1 (0/1)": ((24, "bit", 0), 1.0),
    "Grupo Activación AG2 (0/1)": ((24, "bit", 1), 1.0),
    "Grupo Activación AG3 (0/1)": ((24, "bit", 2), 1.0),
    "Grupo Activación AG4 (0/1)": ((24, "bit", 3), 1.0),
    "Grupo Activación AG5 (0/1)": ((24, "bit", 4), 1.0),
    "Grupo Activación AG6 (0/1)": ((24, "bit", 5), 1.0),
    "Grupo Activación AG7 (0/1)": ((24, "bit", 6), 1.0),
    "Grupo Activación AG8 (0/1)": ((24, "bit", 7), 1.0),
    "Combustible (%)": ((25, "ratio", 26), 100.0),
    "Combustible (L)": (25, 1.0),
    "Capacidad Combustible (L)": (26, 1.0),
    "Consumo Combustible / tick": (43, 1.0),
    "Masa Cargada (kg)": (27, 1.0),
    "Daño": (28, 1.0),
    "Resistencia Aerodinámica": (29, 1.0),
    "RPM Motor 1": (30, 1.0),
    "RPM Motor 2": (31, 1.0),
    "RPM Motor 3": (32, 1.0),
    "RPM Motor 4": (33, 1.0),
    "Densidad Aire": (34, 1.0),
    "Temperatura (K)": (35, 1.0),
    "Presión Dinámica (Pa)": (46, 1.0),
    "Tren Aterrizaje (0/1)": (36, 1.0),
    "Freno Parking (0/1)": (37, 1.0),
    "VTOL (%)": (38, 100.0),
    "Daño Crítico (0/1)": (44, 1.0),
    "Velocidad del Sonido (m/s)": (45, 1.0),
    "Alerta Radar RWR (0/1/2)": (54, 1.0),
    "En Tierra / WOW (0/1)": (55, 1.0),
    "Mapa Origen X (m)": (50, 1.0),
    "Mapa Origen Z (m)": (51, 1.0),
    "Mapa Tamaño X (m)": (52, 1.0),
    "Mapa Tamaño Z (m)": (53, 1.0),
}
VAR_NAMES = list(TELEMETRY_VARS.keys())
LEGACY_VAR_ALIASES = {
    "VTOL (0/1)": (38, 1.0),
}


def _resolve_telemetry_var(name: str, default: tuple = (41, 1.0)) -> tuple:
    return TELEMETRY_VARS.get(name) or LEGACY_VAR_ALIASES.get(name, default)

HW_TYPES = [
    "Tira LED (WS2812)",
    "LED Botonera (ON/OFF)",
    "LED WS2812 Individual (ON/OFF)",
    "Servo (0-180°)",
    "Ventilador / Motor (PWM 0-255)",
    "Ventilador / Motor HW-095 (L298N)",
    "Pantalla TM1637 (6 dígitos)",
    "Pantalla TFT — Mapa Navegación",
    "Pantalla TFT — Giroscopio / Horizonte (PFD)",
    "Pantalla TFT — Radar Táctico",
    "Pantalla TFT — Radar Air-Ground (A-G)",
    "Pantalla TFT — Pista Aterrizaje (Runway)",
    "Pantalla TFT — Reloj / Indicador (Dato)",
    "Pantalla TFT — Cámara Otro Jugador",
]

TFT_NAV_TYPES = {
    "Mapa Navegación TFT (ESP32 + GC9A01)",
    "Pantalla TFT — Mapa Navegación",
    "Pantalla TFT — Giroscopio / Horizonte (PFD)",
    "Pantalla TFT — Radar Táctico",
    "Pantalla TFT — Radar Air-Ground (A-G)",
    "Pantalla TFT — Pista Aterrizaje (Runway)",
    "Pantalla TFT — Cámara Otro Jugador",
}

TFT_GAUGE_TYPES = {
    'Pantalla TFT Redonda 1.28"',
    "Pantalla TFT — Reloj / Indicador (Dato)",
}

COCKPIT_VARIABLES = {
    "Pantalla 1: Siguiente Modo (Mapa/Giro/Radar/A-G/Pista/Reloj/Cám)": "ACT:SCR_NEXT",
    "Pantalla 1: Mapa Navegación": "ACT:SCR_MAP",
    "Pantalla 1: Giroscopio / Horizonte (PFD)": "ACT:SCR_PFD",
    "Pantalla 1: Radar Táctico": "ACT:SCR_RADAR",
    "Pantalla 1: Radar Air-Ground (A-G)": "ACT:SCR_AG",
    "Pantalla 1: Pista Aterrizaje (Runway)": "ACT:SCR_RWY",
    "Pantalla 1: Reloj / Indicador": "ACT:SCR_GAUGE",
    "Pantalla 1: Cámara Avión / Jugador (B/N)": "ACT:SCR_CAM",
    "Pantalla 2: Siguiente Modo (Mapa/Giro/Radar/A-G/Pista/Reloj/Cám)": "ACT:SCR2_NEXT",
    "Pantalla 2: Mapa Navegación": "ACT:SCR2_MAP",
    "Pantalla 2: Giroscopio / Horizonte (PFD)": "ACT:SCR2_PFD",
    "Pantalla 2: Radar Táctico": "ACT:SCR2_RADAR",
    "Pantalla 2: Radar Air-Ground (A-G)": "ACT:SCR2_AG",
    "Pantalla 2: Pista Aterrizaje (Runway)": "ACT:SCR2_RWY",
    "Pantalla 2: Reloj / Indicador": "ACT:SCR2_GAUGE",
    "Pantalla 2: Cámara Avión / Jugador (B/N)": "ACT:SCR2_CAM",
    "Cámara: Siguiente Avión (Mío/Otros)": "ACT:CAM_NEXT",
    "Cámara: Avión Anterior": "ACT:CAM_PREV",
    "Cámara: Cambiar Vista (Orbit/Cola/Cab/Cam1..)": "ACT:CAM_POV",
    "Cámara: Vista Mapa Jugador (0% lag)": "ACT:CAM_MAP",
    "Modo Air-Ground: Alternar Aire (A-A) ↔ Tierra (A-G)": "ACT:AIR_GROUND_TOGGLE",
    "Radar: Cambiar Filtro (ALL / A-A / A-G)": "ACT:RF_NEXT",
    "Mapa: Cambiar Zoom (15/30/60/120)": "ACT:ZOOM_NEXT",
    "Mapa: Rumbo-Arriba / Norte-Arriba": "ACT:HDG_TOGGLE",
    "Mapa: Borrar Rastro de Vuelo": "ACT:TRAIL_CLEAR",
    "Pista Aterrizaje: Siguiente Pista": "ACT:RWY_NEXT",
    "Pista Aterrizaje: Pista Anterior": "ACT:RWY_PREV",
    "Pista Aterrizaje: Pista Más Cercana (AUTO)": "ACT:RWY_NEAREST",
    "Perfil Multi Controlador: Siguiente Perfil": "ACT:PROFILE_NEXT",
}
VARIABLE_CODE_TO_LABEL = {v: k for k, v in COCKPIT_VARIABLES.items()}

BUTTON_MODES = {
    "Pulso (al pulsar)": "pulse",
    "Toggle (pulsar y soltar)": "toggle",
    "Mantener (Hold tecla)": "hold",
    "Sincro Telemetría (ON=1/OFF=0)": "sync",
    "Sincro Invertida (ON=0/OFF=1)": "sync_inv",
}
BUTTON_MODE_CODE_TO_LABEL = {v: k for k, v in BUTTON_MODES.items()}

SYNC_TELEMETRY_VARS = ["Tren Aterrizaje (0/1)"] + [
    k for k in VAR_NAMES if "(0/1)" in k and k != "Tren Aterrizaje (0/1)"
]


def normalize_button_entry(entry) -> dict:
    """Normaliza una entrada de button_map (string clásico o dict con modo/sincro)."""
    if isinstance(entry, dict):
        act = str(entry.get("action", "")).strip()
        mode = str(entry.get("mode", "pulse")).strip()
        if mode not in BUTTON_MODE_CODE_TO_LABEL:
            mode = "pulse"
        sync_var = str(entry.get("sync_var", "")).strip()
        return {"action": act, "mode": mode, "sync_var": sync_var}
    return {"action": str(entry or "").strip(), "mode": "pulse", "sync_var": ""}


WS_LED_COLORS: dict[str, int] = {
    "Verde": 1,
    "Rojo": 2,
    "Azul": 3,
    "Amarillo": 4,
    "Cian": 5,
    "Blanco": 6,
    "Naranja": 7,
}
WS_LED_COLOR_ID_TO_LABEL: dict[int, str] = {v: k for k, v in WS_LED_COLORS.items()}
WS_LED_COLOR_HEX: dict[int, str] = {
    1: "#00DC00",
    2: "#FF2828",
    3: "#1E6EFF",
    4: "#FFC800",
    5: "#00DCFF",
    6: "#E6E6E6",
    7: "#FF5A00",
}


def normalize_btn_led_entry(key: str, raw: object) -> dict | None:
    """Normaliza una entrada de btn_led_map (clave 'btn' o 'COMx:btn')."""
    key_str = str(key or "").strip()
    key_port = ""
    btn_str = key_str
    if ":" in key_str:
        p_part, b_part = key_str.split(":", 1)
        key_port = p_part.strip().upper()
        btn_str = b_part.strip()

    btn_val = int(btn_str) if btn_str.isdigit() else 0
    if isinstance(raw, dict):
        if btn_val <= 0:
            try:
                btn_val = int(raw.get("btn", 0))
            except (TypeError, ValueError):
                btn_val = 0
        port_raw = str(raw.get("port", key_port) or "").strip().upper()
        port_val = "" if port_raw in ("", "*", "ALL", "TODAS") else port_raw
        try:
            led_val = int(raw.get("led", 0))
        except (TypeError, ValueError):
            return None
        try:
            col_val = int(raw.get("color", 2))
        except (TypeError, ValueError):
            col_val = 2
        invert_val = bool(raw.get("invert", False))
    else:
        port_val = "" if key_port in ("", "*", "ALL", "TODAS") else key_port
        try:
            led_val = int(raw)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None
        col_val = 2
        invert_val = False

    if not (1 <= btn_val <= 30) or not (1 <= led_val <= 30):
        return None
    if not (1 <= col_val <= 7):
        col_val = 2
    return {
        "btn": btn_val,
        "led": led_val,
        "color": col_val,
        "port": port_val,
        "invert": invert_val,
    }


def _tft_nav_mode_id(ct: str) -> int:
    if "Cámara" in ct or "Jugador" in ct:
        return 6
    if "Air-Ground" in ct or "(A-G)" in ct:
        return 5
    if "Pista Aterrizaje" in ct:
        return 4
    if "Giroscopio" in ct:
        return 1
    if "Radar" in ct:
        return 2
    return 0

DEFAULT_CONFIG = {
    "arduinos": [
        {
            "name": "Arduino Pro Micro Principal",
            "port": "COM25",
            "protocol": "KV",
            "channels": [
                {"channel": "L1", "type": "Tira LED (WS2812)", "var": "Altitud AGL (m)", "pins": "15", "min": 100.0, "max": 15.0, "invert": False},
                {"channel": "S1", "type": "Servo (0-180°)", "var": "Pitch (°)", "pins": "9", "min": 180.0, "max": 100.0, "invert": False},
                {"channel": "D1", "type": "Pantalla TM1637 (6 dígitos)", "var": "Velocidad (km/h)", "pins": "3,4", "min": 0.0, "max": 0.0, "invert": False},
                {"channel": "D2", "type": "Pantalla TM1637 (6 dígitos)", "var": "Altitud AGL (m)", "pins": "5,6", "min": 0.0, "max": 0.0, "invert": False},
            ],
        }
    ],
    "button_map": {
        "1": "G",
        "2": "B",
        "3": "1",
        "4": "2",
    },
    "btn_led_map": {},
}


def _build_vk_map() -> dict[str, int]:
    vk = {
        "SPACE": 0x20, "ENTER": 0x0D, "TAB": 0x09, "ESC": 0x1B, "BACKSPACE": 0x08,
        "SHIFT": 0x10, "CTRL": 0x11, "ALT": 0x12,
        "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28,
    }
    for c in range(ord("A"), ord("Z") + 1):
        vk[chr(c)] = c
    for d in range(10):
        vk[str(d)] = 0x30 + d
    for f in range(1, 13):
        vk[f"F{f}"] = 0x70 + (f - 1)
    return vk


HID_ONLY_ACTION = "(Solo Joystick HID)"
VK_MAP = _build_vk_map()
KEY_CHOICES = [HID_ONLY_ACTION] + sorted(VK_MAP.keys())


def _vk_scan(key_name: str) -> tuple[int | None, int]:
    vk = VK_MAP.get(key_name.strip().upper())
    if not vk:
        return None, 0
    try:
        scan = int(ctypes.windll.user32.MapVirtualKeyW(vk, 0))
    except Exception:
        scan = 0
    return vk, scan


def press_key(key_name: str) -> None:
    """Simula pulsación de tecla Windows vía keybd_event con ScanCode hardware (compatible Unity/SP2)."""
    vk, scan = _vk_scan(key_name)
    if not vk:
        return
    try:
        ctypes.windll.user32.keybd_event(vk, scan, 0, 0)
        time.sleep(0.065)
        ctypes.windll.user32.keybd_event(vk, scan, 2, 0)
    except Exception:
        pass


def key_down(key_name: str) -> None:
    """Mantiene pulsada una tecla Windows vía keybd_event con ScanCode hardware."""
    vk, scan = _vk_scan(key_name)
    if not vk:
        return
    try:
        ctypes.windll.user32.keybd_event(vk, scan, 0, 0)
    except Exception:
        pass


def key_up(key_name: str) -> None:
    """Suelta una tecla Windows vía keybd_event con ScanCode hardware."""
    vk, scan = _vk_scan(key_name)
    if not vk:
        return
    try:
        ctypes.windll.user32.keybd_event(vk, scan, 2, 0)
    except Exception:
        pass


def get_config_path() -> str:
    return os.path.join(get_data_dir(), "config.json")


def get_profiles_dir() -> str:
    return os.path.join(get_data_dir(), "profiles")


def load_config() -> dict:
    cfg_path = get_config_path()
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and "arduinos" in data:
                data.setdefault("button_map", dict(DEFAULT_CONFIG["button_map"]))
                data.setdefault("btn_led_map", {})
                return data
        except Exception:
            pass
    return copy.deepcopy(DEFAULT_CONFIG)


def save_config(cfg: dict) -> None:
    cfg_path = get_config_path()
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def parse_float(fields: list[str], idx: int | tuple, mult: float = 1.0) -> float:
    if isinstance(idx, tuple):
        f_idx, kind, sub_idx = idx
        if f_idx < 0 or f_idx >= len(fields):
            return 0.0
        raw = fields[f_idx]
        if kind == "bit":
            return (1.0 * mult) if (0 <= sub_idx < len(raw) and raw[sub_idx] == "1") else 0.0
        if kind == "ratio":
            try:
                num = float(fields[f_idx])
                den = float(fields[sub_idx]) if 0 <= sub_idx < len(fields) else 0.0
                return ((num / den) * mult) if den > 0.001 else 0.0
            except (ValueError, TypeError):
                return 0.0
        if kind == "csv":
            parts = raw.split(",")
            if 0 <= sub_idx < len(parts):
                try:
                    return float(parts[sub_idx]) * mult
                except (ValueError, TypeError):
                    return 0.0
        if kind == "wind_dir":
            try:
                spd = float(fields[f_idx]) * mult
            except (ValueError, TypeError):
                return 0.0
            aos = 0.0
            if abs(spd) >= 8.0 and 10 < len(fields):
                try:
                    aos = float(fields[10])
                except (ValueError, TypeError):
                    aos = 0.0
            if spd < 0.0:
                spd = -spd
                aos += 180.0
            proj = math.cos(math.radians(aos - float(sub_idx)))
            return (spd * proj) if proj > 0.0 else 0.0
        return 0.0

    if idx < 0 or idx >= len(fields):
        return 0.0
    try:
        return float(fields[idx]) * mult
    except (ValueError, TypeError):
        return 0.0


def compute_channel_value(ch: dict, fields: list[str]) -> int:
    """Calcula el valor entero final a enviar al Arduino según el tipo de hardware."""
    var_name = ch.get("var", "Altitud AGL (m)")
    idx, mult = _resolve_telemetry_var(var_name, (41, 1.0))
    val = parse_float(fields, idx, mult)
    hw_type = ch.get("type", "")
    p_min = float(ch.get("min", 0.0))
    p_max = float(ch.get("max", 100.0))
    invert = bool(ch.get("invert", False))

    if hw_type == "Tira LED (WS2812)":
        step = max(0.01, p_min)
        max_leds = max(1, min(60, int(p_max)))
        leds = int(min(max(val // step, 0), max_leds))
        return (max_leds - leds) if invert else leds

    if hw_type in ("LED Botonera (ON/OFF)", "LED WS2812 Individual (ON/OFF)"):
        threshold = p_min if p_min != 0 else 0.5
        on = val >= threshold
        if invert:
            on = not on
        return 1 if on else 0

    if hw_type == "Servo (0-180°)":
        span_deg = max(1.0, min(180.0, p_min if p_min > 0 else 180.0))
        if "(0/1)" in var_name:
            norm = 1.0 if val >= 0.5 else 0.0
        elif "(%)" in var_name:
            norm = max(0.0, min(1.0, val / 100.0))
        elif var_name == "Combustible (L)":
            fcap = parse_float(fields, 26, 1.0)
            norm = max(0.0, min(1.0, val / fcap)) if fcap > 0.01 else 0.0
        elif "Heading" in var_name:
            norm = (val % 360.0) / 360.0
        elif "Fuerza G" in var_name:
            norm = max(0.0, min(1.0, (val + 3.0) / 12.0))
        elif "Velocidad (km/h)" in var_name or "TAS" in var_name or "Ground Speed" in var_name:
            norm = max(0.0, min(1.0, val / 900.0))
        elif "Velocidad (nudos)" in var_name or "mph" in var_name:
            norm = max(0.0, min(1.0, val / 500.0))
        elif "Velocidad (m/s)" in var_name:
            norm = max(0.0, min(1.0, val / 250.0))
        elif "Altitud" in var_name:
            norm = max(0.0, min(1.0, val / 5000.0))
        elif "RPM" in var_name:
            norm = max(0.0, min(1.0, val / 10000.0))
        elif "Mach" in var_name:
            norm = max(0.0, min(1.0, val / 2.5))
        elif "Trim" in var_name or "Input" in var_name:
            norm = max(0.0, min(1.0, (val + 1.0) / 2.0))
        else:
            norm = max(0.0, min(1.0, (val + 45.0) / 90.0))
        if invert:
            norm = 1.0 - norm
        start_deg = 90.0 - (span_deg / 2.0)
        return int(round(max(0.0, min(180.0, start_deg + norm * span_deg))))

    if hw_type in ("Ventilador / Motor (PWM 0-255)", "Ventilador / Motor HW-095 (L298N)"):
        span = (p_max - p_min) if abs(p_max - p_min) > 0.001 else 1.0
        norm = max(0.0, min(1.0, (val - p_min) / span))
        if invert:
            norm = 1.0 - norm
        if norm <= 0.005:
            return 0
        try:
            power_pct = max(10.0, min(100.0, float(ch.get("power_pct", 50.0))))
        except (TypeError, ValueError):
            power_pct = 50.0
        max_pwm = 255.0 * (power_pct / 100.0)
        min_spin = min(90.0, max_pwm * 0.85)
        pwm = min_spin + norm * max(0.0, max_pwm - min_spin)
        return int(round(max(0.0, min(255.0, pwm))))

    return int(round(max(-99999, min(999999, val))))


def _is_esp32_native_usb(port: str) -> bool:
    """Detecta si un puerto COM pertenece a un ESP32 con USB nativo (VID 0x303A)."""
    port_u = (port or "").strip().upper()
    if not port_u:
        return False
    try:
        for p in serial.tools.list_ports.comports():
            if (p.device or "").strip().upper() == port_u and getattr(p, "vid", None) == 0x303A:
                return True
    except Exception:
        pass
    return False


def _is_esp32_port(port: str) -> bool:
    """Detecta si un puerto COM pertenece a un ESP32/ESP32-S3 (USB JTAG o CP210x/CH9102)."""
    port_u = (port or "").strip().upper()
    if not port_u:
        return False
    try:
        for p in serial.tools.list_ports.comports():
            if (p.device or "").strip().upper() != port_u:
                continue
            vid = getattr(p, "vid", None)
            desc = (p.description or "").upper()
            if vid == 0x303A or "CP210" in desc or "CH9102" in desc:
                return True
    except Exception:
        pass
    return False


class ArduinoWorker:
    """Gestiona la conexión Serial independiente (telemetría + botones) de un Arduino."""

    def __init__(self, board_cfg: dict, button_map: dict, on_button_cb, owner_mgr=None, btn_led_map: dict | None = None):
        self.cfg = board_cfg
        self.button_map = button_map
        self.btn_led_map = btn_led_map if btn_led_map is not None else {}
        self.on_button_cb = on_button_cb
        self.owner_mgr = owner_mgr
        self.conn = None
        self.paused = False
        port_lbl = (board_cfg.get("port") or "").strip() or "sin COM"
        self.status = f"{port_lbl}: conectando…"
        self.color = "orange"
        self.last_retry = 0.0
        self.open_time = 0.0
        self.cfg_sent = False
        self.bmode_sent = False
        self.bled_sent = False
        self.last_sent = ""
        self.last_send_time = 0.0
        self.last_tgts_sent = ""
        self.last_tgts_time = 0.0
        self.last_scr_cmd = ""
        self.last_scr2_cmd = ""
        self.last_values: dict[str, int] = {}
        self._motor_smooth: dict[str, float] = {}
        self._motor_smooth_ts: dict[str, float] = {}
        self._last_cam_sent_ts = 0.0
        self._last_cam_frame_id = -1
        self._last_cam_nav_ts = 0.0
        self.btn_states: dict[str, int] = {}
        self.held_keys: dict[str, str] = {}
        self._sync_last_pulse: dict[str, float] = {}
        self._sync_retries: dict[str, int] = {}
        self._sync_last_telem: dict[str, int] = {}
        self._pending_cmds: list[str] = []
        self._write_timeouts = 0
        self.stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.lock = threading.Lock()

    def _release_held_keys(self) -> None:
        with self.lock:
            keys = list(self.held_keys.values())
            self.held_keys.clear()
        for k in keys:
            key_up(k)

    @staticmethod
    def _build_bmode_line(bmap: dict) -> str:
        pairs: list[str] = []
        for btn_id, raw in bmap.items():
            bid = str(btn_id).strip()
            if not bid.isdigit():
                continue
            entry = normalize_button_entry(raw)
            act = entry.get("action", "")
            mode = entry.get("mode", "pulse")
            if not act:
                continue
            if act == HID_ONLY_ACTION:
                if mode == "toggle":
                    pairs.append(f"{bid}=1")
                elif mode in ("sync", "sync_inv"):
                    pairs.append(f"{bid}=2")
            elif not act.startswith("ACT:") and mode in ("toggle", "hold", "sync", "sync_inv"):
                pairs.append(f"{bid}=2")
        return "BMODE:" + ";".join(pairs) + ";\n"

    @staticmethod
    def _build_bled_line(btn_led_map: dict, board_port: str = "") -> str:
        port_u = (board_port or "").strip().upper()
        resolved: dict[int, dict] = {}
        if isinstance(btn_led_map, dict):
            # 1. Entradas globales primero
            for k, raw in btn_led_map.items():
                entry = normalize_btn_led_entry(k, raw)
                if entry and entry["port"] == "":
                    resolved[entry["btn"]] = entry
            # 2. Overrides específicos de esta placa (puerto COM)
            if port_u:
                for k, raw in btn_led_map.items():
                    entry = normalize_btn_led_entry(k, raw)
                    if entry and entry["port"] == port_u:
                        resolved[entry["btn"]] = entry
        pairs = [
            f"{bid}={e['led']},{e['color']},{1 if e['invert'] else 0}"
            for bid, e in sorted(resolved.items())
        ]
        return "BLED:" + ";".join(pairs) + ";\n"

    def _fire_entry_action(self, board_name: str, btn_id: str, action: str, suffix: str = "") -> str:
        if not action:
            self.on_button_cb(board_name, btn_id, suffix.strip() if suffix else "")
            return ""
        if action == HID_ONLY_ACTION:
            if "[Toggle]" not in suffix:
                self.queue_command(f"HPULSE:{btn_id}")
            self.on_button_cb(board_name, btn_id, f"HID Botón {btn_id}{suffix}")
            return f"HID:{btn_id}"
        if action.startswith("ACT:"):
            desc = action
            if self.owner_mgr is not None:
                desc = self.owner_mgr.execute_variable_action(action)
            self.on_button_cb(board_name, btn_id, f"{desc}{suffix}")
            return desc
        threading.Thread(target=press_key, args=(action,), daemon=True).start()
        self.on_button_cb(board_name, btn_id, f"{action}{suffix}")
        return action

    def _handle_button_signal(self, board_name: str, btn_id: str, state: int, has_state: bool, entry: dict) -> None:
        action = entry.get("action", "")
        mode = entry.get("mode", "pulse")
        if not has_state:
            self._fire_entry_action(board_name, btn_id, action)
            return

        with self.lock:
            prev = self.btn_states.get(btn_id)
            self.btn_states[btn_id] = state
            if prev is not None and prev != state:
                self._sync_retries[btn_id] = 0
                self._sync_last_pulse[btn_id] = 0.0

        # Snapshot inicial desde QBTN: registrar posición física sin disparar pulsos falsos
        if prev is None:
            if mode in ("sync", "sync_inv") and action:
                lbl = "ON" if state else "OFF"
                self.on_button_cb(board_name, btn_id, f"Estado inicial {lbl} (Sincro)")
            return

        if state == prev:
            return

        if mode == "pulse":
            if state == 1:
                self._fire_entry_action(board_name, btn_id, action)
        elif mode == "toggle":
            self._fire_entry_action(board_name, btn_id, action, " [Toggle]")
        elif mode == "hold":
            if action.startswith("ACT:"):
                if state == 1:
                    self._fire_entry_action(board_name, btn_id, action, " [Hold]")
            elif action:
                if state == 1:
                    key_down(action)
                    with self.lock:
                        self.held_keys[btn_id] = action
                    self.on_button_cb(board_name, btn_id, f"{action} [Hold ON]")
                else:
                    with self.lock:
                        held = self.held_keys.pop(btn_id, action)
                    key_up(held)
                    self.on_button_cb(board_name, btn_id, f"{held} [Hold OFF]")
        elif mode in ("sync", "sync_inv"):
            lbl = "ON" if state else "OFF"
            self.on_button_cb(board_name, btn_id, f"Interruptor {lbl} (Sincro)")

    def _process_sync_buttons(self, fields: list[str], bmap: dict, board_name: str, now: float) -> None:
        for btn_id, raw_entry in bmap.items():
            entry = normalize_button_entry(raw_entry)
            mode = entry.get("mode", "pulse")
            action = entry.get("action", "")
            if mode not in ("sync", "sync_inv") or not action:
                continue
            with self.lock:
                if btn_id not in self.btn_states:
                    continue
                phys = self.btn_states[btn_id]
                last_telem = self._sync_last_telem.get(btn_id)
                retries = self._sync_retries.get(btn_id, 0)
                last_pulse = self._sync_last_pulse.get(btn_id, 0.0)

            sv = entry.get("sync_var") or "Tren Aterrizaje (0/1)"
            idx, mult = _resolve_telemetry_var(sv, (36, 1.0))
            game_state = 1 if parse_float(fields, idx, mult) >= 0.5 else 0

            if last_telem != game_state:
                with self.lock:
                    self._sync_last_telem[btn_id] = game_state
                    self._sync_retries[btn_id] = 0
                retries = 0

            desired = phys if mode == "sync" else (1 - phys)
            if desired == game_state:
                if retries != 0:
                    with self.lock:
                        self._sync_retries[btn_id] = 0
                continue

            if retries < 2 and (now - last_pulse) >= 2.5:
                with self.lock:
                    self._sync_last_pulse[btn_id] = now
                    self._sync_retries[btn_id] = retries + 1
                self._fire_entry_action(board_name, btn_id, action, f" [Sincro {sv}→{desired}]")

    def queue_command(self, cmd: str) -> None:
        if not cmd:
            return
        with self.lock:
            self._pending_cmds.append(cmd if cmd.endswith("\n") else cmd + "\n")

    def start_thread(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self.stop_event.clear()

        def _loop():
            while not self.stop_event.is_set():
                if self.owner_mgr is not None and self.owner_mgr.stop_event.is_set():
                    break
                fields = self.owner_mgr.get_active_fields() if self.owner_mgr is not None else None
                try:
                    self.step(fields)
                except Exception:
                    pass
                time.sleep(0.02)

        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()

    def update_config(self, board_cfg: dict, button_map: dict, btn_led_map: dict | None = None) -> None:
        self._release_held_keys()
        with self.lock:
            old_port = (self.cfg.get("port") or "").strip().upper()
            new_port = (board_cfg.get("port") or "").strip().upper()
            port_changed = old_port != new_port
            self.cfg = board_cfg
            self.button_map = button_map
            if btn_led_map is not None:
                self.btn_led_map = btn_led_map
            self.cfg_sent = False
            self.bmode_sent = False
            self.bled_sent = False
            self.last_scr_cmd = ""
        self.last_scr2_cmd = ""
        if port_changed:
            self.reconnect()

    def set_paused(self, paused: bool) -> None:
        """Pausa y cierra el puerto temporalmente (útil para flashear firmware)."""
        with self.lock:
            self.paused = paused
            if paused and self.conn:
                try:
                    self.conn.close()
                except Exception:
                    pass
                self.conn = None
                self.status = f"{self.cfg['port']}: pausado (flasheo)"
                self.color = "orange"
            elif not paused:
                self.last_retry = 0.0

    def reconnect(self) -> None:
        with self.lock:
            if self.conn:
                try:
                    self.conn.close()
                except Exception:
                    pass
                self.conn = None
            self.last_retry = 0.0
            self._write_timeouts = 0

    def _has_port_conflict(self, port: str) -> bool:
        port_u = port.strip().upper()
        if not port_u or self.owner_mgr is None:
            return False
        workers = list(self.owner_mgr.workers)
        my_idx = workers.index(self) if self in workers else None
        for idx, other in enumerate(workers):
            if other is self:
                continue
            other_port = (other.cfg.get("port") or "").strip().upper()
            if other_port != port_u:
                continue
            if other.conn is not None or (my_idx is not None and idx < my_idx):
                return True
        return False

    def _try_open(self, port: str):
        port = (port or "").strip()
        if not port:
            with self.lock:
                self.status = "Sin COM asignado"
                self.color = "orange"
            return None
        if self._has_port_conflict(port):
            with self.lock:
                self.status = f"{port}: puerto duplicado en otra placa"
                self.color = "orange"
            return None
        try:
            c = serial.Serial()
            c.port = port
            c.baudrate = BAUDRATE
            c.timeout = 0.01
            c.write_timeout = 0.6
            if _is_esp32_native_usb(port):
                # DTR activo para TinyUSB CDC (necesario para recibir BTN:); RTS bajo evita reseteo
                c.dtr = True
                c.rts = False
            elif _is_esp32_port(port):
                # Evitar toggle de DTR/RTS en puentes serie ESP32 para no resetear la placa
                c.dtr = False
                c.rts = False
            c.open()
            with self.lock:
                self.status = f"{port}: conectado"
                self.color = "green"
                self._write_timeouts = 0
            return c
        except serial.SerialException as e:
            msg = str(e)
            if "Acceso denegado" in msg or "PermissionError" in msg or "Access is denied" in msg:
                st, col = f"{port}: ocupado (cierra otro monitor/puerto)", "orange"
            else:
                st, col = f"{port}: no conectado", "gray"
            with self.lock:
                self.status = st
                self.color = col
            return None

    def _write_serial(self, conn, payload: bytes, port: str) -> bool:
        try:
            conn.write(payload)
            self._write_timeouts = 0
            return True
        except serial.SerialTimeoutException:
            self._write_timeouts += 1
            if self._write_timeouts >= 4:
                self._close_conn_error(conn, f"{port}: timeout al escribir, reintentando…")
            return False
        except Exception:
            self._close_conn_error(conn, f"{port}: desconectado, reintentando…")
            return False

    def _close_conn_error(self, conn, msg: str) -> None:
        try:
            conn.close()
        except Exception:
            pass
        with self.lock:
            if self.conn is conn:
                self.conn = None
            self._write_timeouts = 0
            self.status = msg
            self.color = "red"

    @staticmethod
    def _format_nav_line(fields: list[str], invert_pitch: bool = False) -> tuple[str, int, float]:
        gx = parse_float(fields, 47, 1.0)
        gz = parse_float(fields, 48, 1.0)
        if gx == 0.0 and gz == 0.0 and len(fields) > 11 and "," in fields[11]:
            gx = parse_float(fields, (11, "csv", 0), 1.0)
            gz = parse_float(fields, (11, "csv", 2), 1.0)
        hdg = parse_float(fields, 7, 1.0)
        gs_kmh = parse_float(fields, 49, 3.6)
        if gs_kmh <= 0.1:
            gs_kmh = parse_float(fields, 3, 3.6)
        alt = parse_float(fields, 4, 1.0)
        agl = parse_float(fields, 41, 1.0)
        pitch = parse_float(fields, 5, 1.0)
        if invert_pitch:
            pitch = -pitch
        roll = parse_float(fields, 6, 1.0)
        mach = parse_float(fields, 40, 1.0)
        thr_pct = parse_float(fields, 17, 100.0)
        fuel = parse_float(fields, 25, 1.0)
        fcap = parse_float(fields, 26, 1.0)
        fuel_pct = (100.0 * fuel / fcap) if fcap > 0.01 else 100.0
        gear = 1 if parse_float(fields, 36, 1.0) >= 0.5 else 0
        warn = int(round(parse_float(fields, 54, 1.0)))
        line = (
            f"NAV:{gx:.1f},{gz:.1f},{hdg:.1f},{gs_kmh:.1f},{alt:.1f},{agl:.1f},{pitch:.1f},{roll:.1f},{mach:.2f},{thr_pct:.0f},{fuel_pct:.0f},{gear},{warn}\n"
        )
        return line, int(round(hdg)), pitch

    def _maybe_send_player_cam(self, conn, port: str, now: float) -> None:
        if self.owner_mgr is None or conn is None:
            return
        self.owner_mgr.request_cam_stream(True)
        frame = self.owner_mgr.get_active_cam_frame()
        if not frame:
            return
        pov = int(frame.get("pov", 0))
        gray = frame.get("gray8") or b""
        min_dt = 0.085 if (_is_esp32_port(port) or pov in (14, 15) or not gray) else 0.7
        if (now - self._last_cam_sent_ts) < min_dt:
            return
        fid = frame.get("frame_id", -1)
        if fid == self._last_cam_frame_id and (now - self._last_cam_sent_ts) < 0.8:
            return

        ply_idx = int(frame.get("ply_idx", 0))
        ply_tot = max(1, int(frame.get("ply_total", 1)))
        spd = int(frame.get("spd_kmh", 0))
        alt = int(frame.get("alt_m", 0))
        hdg = int(frame.get("hdg", 0))
        p10 = int(frame.get("pitch10", 0))
        r10 = int(frame.get("roll10", 0))
        dist_m = int(frame.get("dist_m", 0))
        name = str(frame.get("name", "Jugador")).replace(",", " ").replace("\n", " ")[:20]

        if pov == 14:
            gx = int(frame.get("gx", 0))
            gz = int(frame.get("gz", 0))
            line = f"CAMMAP:{ply_idx},{ply_tot},{gx},{gz},{spd},{alt},{hdg},{dist_m},{name}\n"
            if self._write_serial(conn, line.encode("ascii", "ignore"), port):
                self._last_cam_sent_ts = now
                self._last_cam_frame_id = fid
                with self.lock:
                    self.last_values["T1"] = spd
            return

        if pov == 15 or not gray:
            line = f"CAMPFD:{ply_idx},{ply_tot},{spd},{alt},{hdg},{p10},{r10},{dist_m},{name}\n"
            if self._write_serial(conn, line.encode("ascii", "ignore"), port):
                self._last_cam_sent_ts = now
                self._last_cam_frame_id = fid
                with self.lock:
                    self.last_values["T1"] = spd
            return

        w = int(frame.get("w", 112))
        h = int(frame.get("h", 84))
        hdr = f"CAMG:{w},{h},{ply_idx},{ply_tot},{pov},{spd},{alt},{hdg},{p10},{r10},{dist_m},{name}\n".encode("ascii", "ignore")
        payload = hdr + gray + b"\x55\xAA"
        if self._write_serial(conn, payload, port):
            self._last_cam_sent_ts = now
            self._last_cam_frame_id = fid
            with self.lock:
                self.last_values["T1"] = spd

    def step(self, fields: list[str] | None) -> None:
        with self.lock:
            if self.paused:
                return
            cfg = self.cfg
            bmap = self.button_map
            bled_map = self.btn_led_map
        port = cfg["port"]

        now = time.time()
        if self.conn is None and (now - self.last_retry) >= 3.0:
            self.last_retry = now
            self.conn = self._try_open(port)
            if self.conn:
                self.open_time = now
                self.cfg_sent = False
                self.bmode_sent = False
                self.bled_sent = False

        conn = self.conn
        if conn and not self.cfg_sent and (now - self.open_time) >= 2.2:
            pin_pairs = []
            for c in cfg.get("channels", []):
                pins_txt = str(c.get("pins", "")).strip()
                if not pins_txt:
                    continue
                if c.get("type") == "LED WS2812 Individual (ON/OFF)":
                    parts = [p.strip() for p in pins_txt.split(",") if p.strip()]
                    pin_num = parts[0] if parts else "8"
                    if len(parts) >= 2:
                        led_num = parts[1]
                    else:
                        ch_id = str(c.get("channel", "B1"))
                        led_num = ch_id[1:] if ch_id.startswith("B") and ch_id[1:].isdigit() else "1"
                    try:
                        color_id = max(1, min(7, int(round(float(c.get("max", 1))))))
                    except (TypeError, ValueError):
                        color_id = 1
                    pin_pairs.append(f"{c['channel']}={pin_num},{led_num},{color_id}")
                else:
                    pin_pairs.append(f"{c['channel']}={pins_txt}")
            if pin_pairs:
                self._write_serial(conn, ("CFG:" + ";".join(pin_pairs) + ";\n").encode(), port)
            self._write_serial(conn, b"QBTN\n", port)
            self.cfg_sent = True
            self.bmode_sent = False
            self.bled_sent = False

        conn = self.conn
        if conn and self.cfg_sent and not self.bmode_sent:
            self._write_serial(conn, self._build_bmode_line(bmap).encode(), port)
            self.bmode_sent = True

        conn = self.conn
        if conn and self.cfg_sent and not self.bled_sent:
            self._write_serial(conn, self._build_bled_line(bled_map, port).encode(), port)
            self.bled_sent = True

        conn = self.conn
        if conn and self.cfg_sent:
            with self.lock:
                cmds = list(self._pending_cmds)
                self._pending_cmds.clear()
            for cmd in cmds:
                self._write_serial(conn, cmd.encode(), port)

        conn = self.conn
        if conn:
            try:
                reads = 0
                while conn.in_waiting > 0 and reads < 16:
                    reads += 1
                    line = conn.readline().decode(errors="ignore").strip()
                    if line.startswith("BTN:"):
                        payload = line[4:].strip()
                        if ":" in payload:
                            btn_id, st_str = payload.split(":", 1)
                            btn_id = btn_id.strip()
                            state = 1 if st_str.strip() in ("1", "ON", "LOW") else 0
                            has_state = True
                        else:
                            btn_id = payload
                            state = 1
                            has_state = False
                        entry = normalize_button_entry(bmap.get(btn_id, ""))
                        self._handle_button_signal(cfg["name"], btn_id, state, has_state, entry)
                    elif line == "CAMBTN:NEXT" and self.owner_mgr is not None:
                        desc = self.owner_mgr.execute_variable_action("ACT:CAM_NEXT")
                        self.on_button_cb(cfg["name"], "BOOTx2", desc)
                    elif line == "CAMBTN:POV" and self.owner_mgr is not None:
                        desc = self.owner_mgr.execute_variable_action("ACT:CAM_POV")
                        self.on_button_cb(cfg["name"], "BOOT_L", desc)
            except Exception:
                pass

        if fields is not None:
            self._process_sync_buttons(fields, bmap, cfg["name"], now)

        has_cam_screen = any(_tft_nav_mode_id(c.get("type", "")) == 6 for c in cfg.get("channels", []) if c.get("type", "") in TFT_NAV_TYPES)

        if fields is None:
            # Permitir cambiar el modo visual de las pantallas TFT (T1 y T2) en caliente aunque el juego esté cerrado
            conn = self.conn
            if conn and (now - self.open_time) >= 2.2:
                idle_cam_ch = None
                for ch in cfg.get("channels", []):
                    ct = ch.get("type", "")
                    is_t2 = str(ch.get("channel", "")).upper() == "T2"
                    if ct in TFT_NAV_TYPES:
                        m_id = _tft_nav_mode_id(ct)
                        z_mpp = float(ch.get("min", 0.0))
                        n_up = int(round(float(ch.get("max", 0.0)))) if m_id == 6 else (1 if float(ch.get("max", 0.0)) >= 0.5 else 0)
                        prefix = "SCR2" if is_t2 else "SCR"
                        idle_scr = f"{prefix}:{m_id},{z_mpp:.0f},{n_up}\n"
                        if m_id == 6:
                            idle_cam_ch = (int(round(z_mpp)), n_up)
                        prev_cmd = self.last_scr2_cmd if is_t2 else self.last_scr_cmd
                        if idle_scr != prev_cmd:
                            if idle_cam_ch is not None and self.owner_mgr is not None:
                                with self.owner_mgr.lock:
                                    self.owner_mgr.cam_player_idx = max(0, idle_cam_ch[0])
                                    self.owner_mgr.cam_pov_mode = max(0, idle_cam_ch[1])
                                self.owner_mgr.request_cam_stream(True, force=True)
                            if self._write_serial(conn, idle_scr.encode(), port):
                                if is_t2:
                                    self.last_scr2_cmd = idle_scr
                                else:
                                    self.last_scr_cmd = idle_scr
                    elif ct in TFT_GAUGE_TYPES:
                        g_min = float(ch.get("min", 0.0))
                        g_max = float(ch.get("max", 100.0))
                        if abs(g_max - g_min) < 0.01:
                            g_max = g_min + 100.0
                        lbl = str(ch.get("var", "DATO"))[:24].replace("\n", " ")
                        prefix = "SCR2" if is_t2 else "SCR"
                        idle_scr = f"{prefix}:3,0,0\nGAUGE:{g_min:.1f},{g_min:.1f},{g_max:.1f},{lbl}\n"
                        prev_cmd = self.last_scr2_cmd if is_t2 else self.last_scr_cmd
                        if idle_scr != prev_cmd:
                            if self._write_serial(conn, idle_scr.encode(), port):
                                if is_t2:
                                    self.last_scr2_cmd = idle_scr
                                else:
                                    self.last_scr_cmd = idle_scr
                if has_cam_screen:
                    self._maybe_send_player_cam(conn, port, now)
                else:
                    self._last_cam_frame_id = -1
            return

        vals: dict[str, int] = {}
        ordered_vals: list[int] = []
        nav_lines: list[str] = []
        has_nav_map = False
        pure_screen_channels: set[str] = set()
        for ch in cfg.get("channels", []):
            ctype = ch.get("type", "")
            if ctype in TFT_NAV_TYPES:
                pure_screen_channels.add(ch["channel"])
                is_t2 = str(ch.get("channel", "")).upper() == "T2"
                m_id = _tft_nav_mode_id(ctype)
                z_mpp = float(ch.get("min", 0.0))
                n_up = int(round(float(ch.get("max", 0.0)))) if m_id == 6 else (1 if float(ch.get("max", 0.0)) >= 0.5 else 0)
                prefix = "SCR2" if is_t2 else "SCR"
                scr_line = f"{prefix}:{m_id},{z_mpp:.0f},{n_up}\n"
                prev_cmd = self.last_scr2_cmd if is_t2 else self.last_scr_cmd
                if scr_line != prev_cmd:
                    nav_lines.append(scr_line)
                    if is_t2:
                        self.last_scr2_cmd = scr_line
                    else:
                        self.last_scr_cmd = scr_line
                    if m_id == 6 and self.owner_mgr is not None:
                        with self.owner_mgr.lock:
                            self.owner_mgr.cam_player_idx = max(0, int(round(z_mpp)))
                            self.owner_mgr.cam_pov_mode = max(0, n_up)
                        self.owner_mgr.request_cam_stream(True, force=True)

                if m_id == 6:
                    if (now - self._last_cam_nav_ts) >= 0.22:
                        nav_line, _, _ = self._format_nav_line(fields, False)
                        nav_lines.append(nav_line)
                        self._last_cam_nav_ts = now
                    vals[ch["channel"]] = self.last_values.get(ch["channel"], 0)
                    continue

                has_nav_map = True
                nav_line, hdg_int, pitch_val = self._format_nav_line(fields, m_id == 1 and bool(ch.get("invert", False)))
                nav_lines.append(nav_line)
                vals[ch["channel"]] = int(round(pitch_val)) if m_id == 1 else hdg_int
                continue

            if ctype in TFT_GAUGE_TYPES:
                is_t2 = str(ch.get("channel", "")).upper() == "T2"
                var_name = ch.get("var", "Velocidad (km/h)")
                idx_v, mult_v = _resolve_telemetry_var(var_name, (3, 3.6))
                raw_v = parse_float(fields, idx_v, mult_v)
                g_min = float(ch.get("min", 0.0))
                g_max = float(ch.get("max", 100.0))
                if abs(g_max - g_min) < 0.01:
                    g_max = g_min + 500.0
                lbl = var_name[:24].replace("\n", " ")
                prefix = "SCR2" if is_t2 else "SCR"
                scr_line = f"{prefix}:3,0,0\n"
                prev_cmd = self.last_scr2_cmd if is_t2 else self.last_scr_cmd
                if scr_line != prev_cmd:
                    nav_lines.append(scr_line)
                    if is_t2:
                        self.last_scr2_cmd = scr_line
                    else:
                        self.last_scr_cmd = scr_line
                nav_lines.append(f"GAUGE:{raw_v:.1f},{g_min:.1f},{g_max:.1f},{lbl}\n")
                v_int = int(round(max(-99999, min(999999, raw_v))))
                vals[ch["channel"]] = v_int
                ordered_vals.append(v_int)
                continue

            v = compute_channel_value(ch, fields)
            if ctype == "Servo (0-180°)":
                speed = max(1.0, min(100.0, float(ch.get("max", 100.0))))
                if speed < 100.0:
                    prev = self.last_values.get(ch["channel"], v)
                    step_deg = max(1, int(round(speed * 0.25)))
                    if v > prev:
                        v = min(v, prev + step_deg)
                    elif v < prev:
                        v = max(v, prev - step_deg)
            elif ctype in ("Ventilador / Motor (PWM 0-255)", "Ventilador / Motor HW-095 (L298N)"):
                cid_m = ch["channel"]
                prev_ts = self._motor_smooth_ts.get(cid_m, now)
                dt = max(0.005, min(0.25, now - prev_ts))
                self._motor_smooth_ts[cid_m] = now
                prev_f = self._motor_smooth.get(cid_m, float(v))
                tau = 0.45 if float(v) >= prev_f else 2.5
                alpha = 1.0 - math.exp(-dt / tau)
                smoothed = prev_f + (float(v) - prev_f) * alpha
                if v == 0 and smoothed < 15.0:
                    smoothed = 0.0
                self._motor_smooth[cid_m] = smoothed
                v_smooth = int(round(smoothed))
                if cid_m in self.last_values and v > 0 and v_smooth != v and abs(v_smooth - self.last_values[cid_m]) < 2:
                    v_smooth = self.last_values[cid_m]
                v = v_smooth
            vals[ch["channel"]] = v
            ordered_vals.append(v)

        with self.lock:
            self.last_values = vals

        out_parts: list[str] = list(nav_lines)
        non_nav_vals = {k: v for k, v in vals.items() if k not in pure_screen_channels}
        if non_nav_vals:
            if cfg.get("protocol", "KV") == "CSV":
                out_parts.append(",".join(str(v) for v in ordered_vals) + "\n")
            else:
                out_parts.append(";".join(f"{k}={v}" for k, v in non_nav_vals.items()) + ";\n")
        out_str = "".join(out_parts)

        tgts_line = ""
        if has_nav_map:
            raw_tgts = fields[56].strip() if len(fields) > 56 else ""
            cand_tgts = f"TGTS:{raw_tgts or 'NONE'}\n"
            if (cand_tgts != self.last_tgts_sent and (now - self.last_tgts_time) >= 0.12) or (now - self.last_tgts_time) >= 0.45:
                tgts_line = cand_tgts
                self.last_tgts_sent = cand_tgts
                self.last_tgts_time = now

        payload = out_str + tgts_line
        conn = self.conn
        if payload and conn and (
            (out_str != self.last_sent and (now - self.last_send_time) >= 0.04)
            or (now - self.last_send_time) >= 0.15
            or bool(tgts_line)
        ):
            if self._write_serial(conn, payload.encode(), port) and out_str:
                self.last_sent = out_str
                self.last_send_time = now

        if has_cam_screen and conn and self.cfg_sent:
            self._maybe_send_player_cam(conn, port, now)
        elif not has_cam_screen:
            self._last_cam_frame_id = -1

    def close(self) -> None:
        self.stop_event.set()
        self._release_held_keys()
        with self.lock:
            if self.conn:
                try:
                    self.conn.close()
                except Exception:
                    pass
                self.conn = None


class TelemetryManager:
    """Orquesta el listener UDP 5555, cámara jugador UDP 5556/5557, simulación y workers Arduino."""

    def __init__(self, cli_port: str | None = None):
        self.config = load_config()
        if cli_port and self.config.get("arduinos"):
            self.config["arduinos"][0]["port"] = cli_port

        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.workers_lock = threading.Lock()
        self.latest_fields: list[str] | None = None
        self.packet_count = 0
        self.last_packet_time = 0.0
        self.udp_error: str | None = None
        self.last_btn_msg = "Ningún botón pulsado aún"
        self.last_btn_id = ""
        self.last_btn_board = ""
        self.on_external_config_change = None

        self.cam_player_idx = 0
        self.cam_pov_mode = 0
        self.latest_cam_frame: dict | None = None
        self._cam_reasm: dict[str, object] = {}
        self._last_cam_req_time = 0.0
        self._cam_cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sim_cam_fid = 0
        self._last_sim_cam_ts = 0.0
        self._sim_cam_cache: dict | None = None

        self.sim_enabled = False
        self.sim_values = {
            "speed_kmh": 320.0,
            "alt_agl": 150.0,
            "pitch": 0.0,
            "roll": 0.0,
            "heading": 45.0,
            "global_x": 12797.0,
            "global_z": -5540.0,
            "sim_fly": 0.0,
            "throttle_pct": 65.0,
            "fuel_pct": 82.0,
            "gear": 1.0,
            "park": 0.0,
            "vtol": 0.0,
            "wow": 0.0,
        }
        self._last_sim_tick = time.time()

        self.workers: list[ArduinoWorker] = []
        self.sync_workers()

        threading.Thread(target=self._udp_listener, daemon=True).start()
        threading.Thread(target=self._cam_udp_listener, daemon=True).start()

    def request_cam_stream(self, active: bool, force: bool = False) -> None:
        now = time.time()
        with self.lock:
            if not force and (now - self._last_cam_req_time) < 0.8:
                return
            self._last_cam_req_time = now
            ply = self.cam_player_idx
            pov = self.cam_pov_mode
        msg = f"CAM:{1 if active else 0},{ply},{pov}".encode("ascii")
        try:
            self._cam_cmd_sock.sendto(msg, (UDP_IP, UDP_CMD_PORT))
        except OSError:
            pass

    @staticmethod
    def _resample_gray8(src: bytes, src_w: int, src_h: int, dst_w: int = 112, dst_h: int = 84) -> bytes:
        if src_w <= 0 or src_h <= 0 or len(src) < src_w * src_h:
            return b""
        if src_w == dst_w and src_h == dst_h:
            return src[:dst_w * dst_h]
        x_lut = [(x * src_w) // dst_w for x in range(dst_w)]
        out = bytearray(dst_w * dst_h)
        for dy in range(dst_h):
            sy_off = ((dy * src_h) // dst_h) * src_w
            row_off = dy * dst_w
            for dx in range(dst_w):
                out[row_off + dx] = src[sy_off + x_lut[dx]]
        return bytes(out)

    def _build_sim_cam_frame(self) -> dict:
        now = time.time()
        with self.lock:
            ply_idx = self.cam_player_idx % 2
            req_pov = self.cam_pov_mode
            if req_pov == 14:
                view_idx = 4
                pov_id = 14
            elif req_pov == 15:
                view_idx = 5
                pov_id = 15
            else:
                view_idx = req_pov % 6
                pov_id = 14 if view_idx == 4 else (15 if view_idx == 5 else view_idx)
            if (
                self._sim_cam_cache is not None
                and (now - self._last_sim_cam_ts) < 0.16
                and self._sim_cam_cache.get("ply_idx") == ply_idx
                and self._sim_cam_cache.get("pov") == pov_id
            ):
                return self._sim_cam_cache
            self._sim_cam_fid += 1
            fid = self._sim_cam_fid
            sim_x = float(self.sim_values.get("global_x", 12797.0))
            sim_z = float(self.sim_values.get("global_z", -5540.0))

        w, h = 112, 84
        bases = ("MI AVION", "Piloto_Alpha")
        view_lbls = ("ORBIT", "COLA", "CABINA", "Camera 1", "MAPA", "PFD")
        name = f"{bases[ply_idx]}: {view_lbls[view_idx]}"[:20]
        pitch = 8.0 * math.sin(now * 1.1 + ply_idx * 1.7)
        roll = 22.0 * math.sin(now * 0.7 + ply_idx * 2.1)
        spd = 420 + ply_idx * 95
        alt = 850 + ply_idx * 420
        hdg = int((now * (12 + ply_idx * 6)) % 360)
        if ply_idx == 0:
            gx, gz = int(round(sim_x)), int(round(sim_z))
            dist_m = 0
        else:
            ang = now * 0.4
            px = sim_x + math.cos(ang) * 1400.0
            pz = sim_z + math.sin(ang) * 1400.0
            gx, gz = int(round(px)), int(round(pz))
            dist_m = int(round(math.hypot(px - sim_x, pz - sim_z)))

        gray_bytes = b""
        if pov_id not in (14, 15):
            # Imagen sintética 112x84 en escala de grises (8-bit) con horizonte móvil y silueta
            sky_b = bytes([188 if view_idx in (0, 2) else 166])
            gnd_b = bytes([58 if view_idx in (0, 2) else 48])
            eff_roll = 0.0 if view_idx == 0 else roll
            sin_r = math.sin(math.radians(-eff_roll))
            cos_r = math.cos(math.radians(-eff_roll))
            pitch_px = pitch * 0.9
            buf = bytearray(w * h)
            half_w = w // 2
            half_h = h // 2
            for y in range(h):
                dy = y - half_h
                row_off = y * w
                if abs(sin_r) < 1e-4:
                    is_sky = (dy * cos_r - pitch_px) <= 0
                    buf[row_off:row_off + w] = (sky_b if is_sky else gnd_b) * w
                    if abs(dy * cos_r - pitch_px) < 1.0:
                        buf[row_off:row_off + w] = b"\xF5" * w
                    continue
                if abs(cos_r) < 0.05:
                    split_x = half_w if ((dy * cos_r - pitch_px) > 0) else 0
                    sky_left = True
                else:
                    x_edge = int(round(half_w + (dy * cos_r - pitch_px) / sin_r))
                    split_x = max(0, min(w, x_edge))
                    sky_left = (-(-half_w) * sin_r + dy * cos_r - pitch_px) <= 0
                left_b = sky_b if sky_left else gnd_b
                right_b = gnd_b if sky_left else sky_b
                if split_x > 0:
                    buf[row_off:row_off + split_x] = left_b * split_x
                if split_x < w:
                    buf[row_off + split_x:row_off + w] = right_b * (w - split_x)
                if 0 < split_x < w - 1:
                    buf[row_off + split_x] = 245

            if view_idx in (0, 1, 3):
                # Silueta simple del avión en vistas externas/cámara para verificar nitidez 1:1
                cy = half_h + 6
                for x in range(half_w - 22, half_w + 23):
                    buf[cy * w + x] = 235
                    buf[(cy + 1) * w + x] = 120
                for dy_t in range(-10, 4):
                    buf[(cy + dy_t) * w + half_w] = 245
                    buf[(cy + dy_t) * w + half_w - 1] = 210
            gray_bytes = bytes(buf)

        frame = {
            "frame_id": fid,
            "w": w if pov_id not in (14, 15) else 0,
            "h": h if pov_id not in (14, 15) else 0,
            "ply_idx": ply_idx,
            "ply_total": 2,
            "pov": pov_id,
            "pov_total": 6,
            "gx": gx,
            "gz": gz,
            "spd_kmh": spd,
            "alt_m": alt,
            "hdg": hdg,
            "pitch10": int(round(pitch * 10)),
            "roll10": int(round(roll * 10)),
            "dist_m": dist_m,
            "name": name,
            "gray8": gray_bytes,
            "rx_time": now,
        }
        with self.lock:
            self._sim_cam_cache = frame
            self._last_sim_cam_ts = now
        return frame

    def get_active_cam_frame(self) -> dict | None:
        now = time.time()
        with self.lock:
            lf = self.latest_cam_frame
        if lf is not None and (now - lf.get("rx_time", 0.0)) < 3.0:
            return lf
        if self.sim_enabled:
            return self._build_sim_cam_frame()
        return None

    def _process_cam_udp_packet(self, data: bytes) -> None:
        if len(data) < 30:
            return
        magic = data[:4]
        if magic not in (b"SP2G", b"SP2C"):
            return
        fid, cidx, ctot, w, h, ply_idx, ply_tot, pov, nlen, spd, alt, hdg, p10, r10, dist_m = struct.unpack(
            "<HBBHHBBBBhhhhhi", data[4:30]
        )
        hdr_end = 30 + nlen
        if hdr_end > len(data):
            return
        name = data[30:hdr_end].decode("ascii", errors="ignore").strip() or f"Jugador {ply_idx + 1}"
        chunk = data[hdr_end:]

        if magic == b"SP2G":
            pov_id = pov & 0x0F
            pov_total = (pov >> 4) & 0x0F
            if pov_total == 0:
                pov_total = 5
        else:
            pov_id = 15 if pov == 2 else (1 if pov == 1 else 2)
            pov_total = 3

        if ctot == 0 or w == 0 or h == 0:
            gx, gz = 0, 0
            if pov_id == 14 and len(chunk) >= 8:
                gx, gz = struct.unpack("<ii", chunk[:8])
            frame = {
                "frame_id": fid,
                "w": 0,
                "h": 0,
                "ply_idx": ply_idx,
                "ply_total": max(1, ply_tot),
                "pov": pov_id,
                "pov_total": pov_total,
                "gx": gx,
                "gz": gz,
                "spd_kmh": spd,
                "alt_m": alt,
                "hdg": hdg,
                "pitch10": p10,
                "roll10": r10,
                "dist_m": dist_m,
                "name": name,
                "gray8": b"",
                "rx_time": time.time(),
            }
            with self.lock:
                self.latest_cam_frame = frame
            return

        if cidx >= ctot or ctot > 16:
            return
        if self._cam_reasm.get("frame_id") != fid or self._cam_reasm.get("magic") != magic:
            self._cam_reasm = {
                "frame_id": fid,
                "magic": magic,
                "total": ctot,
                "chunks": {},
            }
        chunks: dict = self._cam_reasm["chunks"]
        chunks[cidx] = chunk
        if len(chunks) == ctot:
            full = b"".join(chunks[i] for i in range(ctot) if i in chunks)
            gray_bytes = b""
            if magic == b"SP2G" and len(full) == w * h:
                gray_bytes = full
            elif magic == b"SP2C" and len(full) == w * h * 2:
                arr = bytearray(w * h)
                for idx in range(w * h):
                    v = full[idx * 2] | (full[idx * 2 + 1] << 8)
                    r = ((v >> 11) & 0x1F) * 255 // 31
                    g = ((v >> 5) & 0x3F) * 255 // 63
                    b = (v & 0x1F) * 255 // 31
                    arr[idx] = (77 * r + 150 * g + 29 * b) >> 8
                gray_bytes = bytes(arr)
            if gray_bytes:
                if (w, h) != (112, 84):
                    gray_bytes = self._resample_gray8(gray_bytes, w, h, 112, 84)
                    w, h = 112, 84
                if gray_bytes:
                    frame = {
                        "frame_id": fid,
                        "w": w,
                        "h": h,
                        "ply_idx": ply_idx,
                        "ply_total": max(1, ply_tot),
                        "pov": pov_id,
                        "pov_total": pov_total,
                        "spd_kmh": spd,
                        "alt_m": alt,
                        "hdg": hdg,
                        "pitch10": p10,
                        "roll10": r10,
                        "dist_m": dist_m,
                        "name": name,
                        "gray8": gray_bytes,
                        "rx_time": time.time(),
                    }
                    with self.lock:
                        self.latest_cam_frame = frame
            self._cam_reasm = {}

    def _cam_udp_listener(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 262144)
        except OSError:
            pass
        try:
            sock.bind((UDP_IP, UDP_CAM_PORT))
        except OSError:
            sock.close()
            return
        sock.settimeout(0.5)
        while not self.stop_event.is_set():
            try:
                data, _ = sock.recvfrom(16384)
                self._process_cam_udp_packet(data)
            except socket.timeout:
                continue
            except Exception:
                continue
        sock.close()

    def _on_button_event(self, board_name: str, btn_id: str, key: str) -> None:
        with self.lock:
            self.last_btn_id = str(btn_id)
            self.last_btn_board = str(board_name)
            if key:
                self.last_btn_msg = f"[{board_name}] Botón {btn_id} → {key}"
            else:
                self.last_btn_msg = f"[{board_name}] Botón {btn_id} (sin asignar)"

    def _tft_workers(self) -> list[ArduinoWorker]:
        all_w = list(self.workers)
        tft_w = []
        for w in all_w:
            chans = w.cfg.get("channels", [])
            if any(c.get("type") in (TFT_NAV_TYPES | TFT_GAUGE_TYPES) for c in chans) or _is_esp32_port(w.cfg.get("port", "")):
                tft_w.append(w)
        return tft_w or all_w

    def execute_variable_action(self, action_code: str) -> str:
        """Ejecuta una acción del sistema Variables (pantallas TFT, Cámara Jugador, Air-Ground, pistas, zoom, rastro, perfiles)."""
        mode_cycle = [
            "Pantalla TFT — Mapa Navegación",
            "Pantalla TFT — Giroscopio / Horizonte (PFD)",
            "Pantalla TFT — Radar Táctico",
            "Pantalla TFT — Radar Air-Ground (A-G)",
            "Pantalla TFT — Pista Aterrizaje (Runway)",
            "Pantalla TFT — Reloj / Indicador (Dato)",
            "Pantalla TFT — Cámara Otro Jugador",
        ]
        direct_mode_map = {
            "ACT:SCR_MAP": "Pantalla TFT — Mapa Navegación",
            "ACT:SCR_PFD": "Pantalla TFT — Giroscopio / Horizonte (PFD)",
            "ACT:SCR_RADAR": "Pantalla TFT — Radar Táctico",
            "ACT:SCR_AG": "Pantalla TFT — Radar Air-Ground (A-G)",
            "ACT:SCR_RWY": "Pantalla TFT — Pista Aterrizaje (Runway)",
            "ACT:SCR_GAUGE": "Pantalla TFT — Reloj / Indicador (Dato)",
            "ACT:SCR_CAM": "Pantalla TFT — Cámara Otro Jugador",
            "ACT:CAM_MAP": "Pantalla TFT — Cámara Otro Jugador",
            "ACT:SCR2_MAP": "Pantalla TFT — Mapa Navegación",
            "ACT:SCR2_PFD": "Pantalla TFT — Giroscopio / Horizonte (PFD)",
            "ACT:SCR2_RADAR": "Pantalla TFT — Radar Táctico",
            "ACT:SCR2_AG": "Pantalla TFT — Radar Air-Ground (A-G)",
            "ACT:SCR2_RWY": "Pantalla TFT — Pista Aterrizaje (Runway)",
            "ACT:SCR2_GAUGE": "Pantalla TFT — Reloj / Indicador (Dato)",
            "ACT:SCR2_CAM": "Pantalla TFT — Cámara Otro Jugador",
        }
        cmd_map = {
            "ACT:ZOOM_NEXT": "CMD:ZOOM_NEXT",
            "ACT:HDG_TOGGLE": "CMD:HDG_TOGGLE",
            "ACT:TRAIL_CLEAR": "CMD:TRAIL_CLEAR",
            "ACT:RWY_NEXT": "CMD:RWY_NEXT",
            "ACT:RWY_PREV": "CMD:RWY_PREV",
            "ACT:RWY_NEAREST": "CMD:RWY_NEAREST",
            "ACT:RF_NEXT": "CMD:RF_NEXT",
        }

        if action_code == "ACT:CAM_NEXT":
            with self.lock:
                tot = self.latest_cam_frame.get("ply_total", 0) if self.latest_cam_frame else (2 if self.sim_enabled else 0)
                if tot > 0:
                    self.cam_player_idx = (self.cam_player_idx + 1) % tot
                else:
                    self.cam_player_idx += 1
                idx = self.cam_player_idx
            self.request_cam_stream(True, force=True)
            return "Mi Avión" if idx == 0 else f"Jugador #{idx}"

        if action_code == "ACT:CAM_PREV":
            with self.lock:
                tot = self.latest_cam_frame.get("ply_total", 0) if self.latest_cam_frame else (2 if self.sim_enabled else 0)
                if tot > 0:
                    self.cam_player_idx = (self.cam_player_idx - 1) % tot
                else:
                    self.cam_player_idx = max(0, self.cam_player_idx - 1)
                idx = self.cam_player_idx
            self.request_cam_stream(True, force=True)
            return "Mi Avión" if idx == 0 else f"Jugador #{idx}"

        if action_code == "ACT:CAM_POV":
            with self.lock:
                pov_tot = self.latest_cam_frame.get("pov_total", 0) if self.latest_cam_frame else (6 if self.sim_enabled else 5)
                pov_tot = max(1, pov_tot)
                self.cam_pov_mode = 0 if self.cam_pov_mode >= pov_tot else ((self.cam_pov_mode + 1) % pov_tot)
                pov = self.cam_pov_mode
            self.request_cam_stream(True, force=True)
            pov_names = {0: "ORBIT", 1: "COLA", 2: "CABINA", 14: "MAPA"}
            return f"Vista: {pov_names.get(pov, f'#{pov + 1}')}"

        if action_code in cmd_map:
            cmd = cmd_map[action_code]
            for w in self._tft_workers():
                w.queue_command(cmd)
            return VARIABLE_CODE_TO_LABEL.get(action_code, action_code)

        if action_code == "ACT:AIR_GROUND_TOGGLE":
            changed = False
            now_ag = False
            bmap = self.config.get("button_map", {})
            for idx, b in enumerate(self.config.get("arduinos", [])):
                for ch in b.get("channels", []):
                    ct = ch.get("type", "")
                    if ct in (TFT_NAV_TYPES | TFT_GAUGE_TYPES):
                        want_ag = (ct != "Pantalla TFT — Radar Air-Ground (A-G)")
                        now_ag = want_ag
                        ch["type"] = "Pantalla TFT — Radar Air-Ground (A-G)" if want_ag else "Pantalla TFT — Radar Táctico"
                        changed = True
                        if idx < len(self.workers):
                            self.workers[idx].update_config(b, bmap)
            if changed:
                save_config(self.config)
                if self.on_external_config_change:
                    try:
                        self.on_external_config_change()
                    except Exception:
                        pass
                return "Modo Air-Ground (A-G)" if now_ag else "Modo Aire-Aire (A-A)"
            for w in self._tft_workers():
                w.queue_command("CMD:RF_TOGGLE")
            return VARIABLE_CODE_TO_LABEL.get(action_code, action_code)

        if action_code in ("ACT:SCR_NEXT", "ACT:SCR2_NEXT") or action_code in direct_mode_map:
            is_scr2 = action_code.startswith("ACT:SCR2_")
            if action_code == "ACT:CAM_MAP":
                with self.lock:
                    self.cam_pov_mode = 14
            changed = False
            now_cam = False
            bmap = self.config.get("button_map", {})
            for idx, b in enumerate(self.config.get("arduinos", [])):
                for ch in b.get("channels", []):
                    ct = ch.get("type", "")
                    ch_id = str(ch.get("channel", "")).upper()
                    if ct in (TFT_NAV_TYPES | TFT_GAUGE_TYPES):
                        if is_scr2 and ch_id != "T2":
                            continue
                        if (not is_scr2) and ch_id == "T2":
                            continue
                        if action_code in ("ACT:SCR_NEXT", "ACT:SCR2_NEXT"):
                            cur_norm = "Pantalla TFT — Mapa Navegación" if ct == "Mapa Navegación TFT (ESP32 + GC9A01)" else (
                                "Pantalla TFT — Reloj / Indicador (Dato)" if ct == 'Pantalla TFT Redonda 1.28"' else ct
                            )
                            pos = mode_cycle.index(cur_norm) if cur_norm in mode_cycle else -1
                            new_type = mode_cycle[(pos + 1) % len(mode_cycle)]
                        else:
                            new_type = direct_mode_map[action_code]
                        ch["type"] = new_type
                        if new_type == "Pantalla TFT — Pista Aterrizaje (Runway)":
                            ch["min"] = 0.0
                        if new_type == "Pantalla TFT — Cámara Otro Jugador":
                            now_cam = True
                            if action_code == "ACT:CAM_MAP":
                                ch["max"] = 14.0
                        changed = True
                        if idx < len(self.workers):
                            self.workers[idx].update_config(b, bmap)
            if changed:
                save_config(self.config)
                self.request_cam_stream(now_cam, force=True)
                if self.on_external_config_change:
                    try:
                        self.on_external_config_change()
                    except Exception:
                        pass
            else:
                scr_id_map = {
                    "ACT:SCR_MAP": 0, "ACT:SCR2_MAP": 0,
                    "ACT:SCR_PFD": 1, "ACT:SCR2_PFD": 1,
                    "ACT:SCR_RADAR": 2, "ACT:SCR2_RADAR": 2,
                    "ACT:SCR_GAUGE": 3, "ACT:SCR2_GAUGE": 3,
                    "ACT:SCR_RWY": 4, "ACT:SCR2_RWY": 4,
                    "ACT:SCR_AG": 5, "ACT:SCR2_AG": 5,
                    "ACT:SCR_CAM": 6, "ACT:SCR2_CAM": 6,
                    "ACT:CAM_MAP": 6,
                }
                if action_code == "ACT:SCR_NEXT":
                    scr_cmd = "CMD:SCR_NEXT"
                elif action_code == "ACT:SCR2_NEXT":
                    scr_cmd = "CMD:SCR2_NEXT"
                elif action_code == "ACT:CAM_MAP":
                    scr_cmd = "SCR:6,0,14"
                else:
                    pfx = "SCR2" if is_scr2 else "SCR"
                    scr_cmd = f"{pfx}:{scr_id_map.get(action_code, 0)},0,0"
                self.request_cam_stream(action_code in ("ACT:SCR_CAM", "ACT:SCR2_CAM", "ACT:CAM_MAP"), force=True)
                for w in self._tft_workers():
                    w.queue_command(scr_cmd)
            if action_code == "ACT:CAM_MAP":
                return "Vista: Mapa Jugador (0% lag)"
            return VARIABLE_CODE_TO_LABEL.get(action_code, action_code)

        if action_code == "ACT:PROFILE_NEXT":
            pdir = get_profiles_dir()
            if os.path.isdir(pdir):
                files = sorted(f for f in os.listdir(pdir) if f.endswith(".json"))
                if files:
                    cur_idx = getattr(self, "_active_profile_idx", -1)
                    nxt_idx = (cur_idx + 1) % len(files)
                    self._active_profile_idx = nxt_idx
                    path = os.path.join(pdir, files[nxt_idx])
                    try:
                        with open(path, "r", encoding="utf-8") as f:
                            data = json.load(f)
                        if isinstance(data, dict) and "arduinos" in data:
                            data.setdefault("button_map", self.config.get("button_map", {}))
                            data.setdefault("btn_led_map", {})
                            self.config = data
                            save_config(self.config)
                            self.sync_workers()
                            if self.on_external_config_change:
                                self.on_external_config_change()
                            return f"Perfil: {files[nxt_idx][:-5]}"
                    except Exception:
                        pass
            return "Sin perfiles guardados"

        return VARIABLE_CODE_TO_LABEL.get(action_code, action_code)

    def sync_workers(self) -> None:
        """Sincroniza workers sin cerrar ni reiniciar las placas que ya están conectadas."""
        bmap = self.config.get("button_map", {})
        bled_map = self.config.get("btn_led_map", {})
        arduinos = self.config.get("arduinos", [])
        with self.workers_lock:
            remaining = list(self.workers)
            assigned: list[ArduinoWorker | None] = [None] * len(arduinos)

            # 1. Mantener intactos los workers cuyo diccionario de placa sigue siendo el mismo
            for idx, b in enumerate(arduinos):
                for w in remaining:
                    if w.cfg is b:
                        with w.lock:
                            w.button_map = bmap
                            w.btn_led_map = bled_map
                            w.bled_sent = False
                        assigned[idx] = w
                        remaining.remove(w)
                        break

            # 2. Para perfiles recargados, reutilizar por puerto COM sin cerrar el puerto abierto
            for idx, b in enumerate(arduinos):
                if assigned[idx] is not None:
                    continue
                b_port = (b.get("port") or "").strip().upper()
                if not b_port:
                    continue
                for w in remaining:
                    if (w.cfg.get("port") or "").strip().upper() == b_port:
                        w.update_config(b, bmap, bled_map)
                        assigned[idx] = w
                        remaining.remove(w)
                        break

            # 3. Crear hilos independientes solo para placas realmente nuevas
            for idx, b in enumerate(arduinos):
                if assigned[idx] is None:
                    w = ArduinoWorker(b, bmap, self._on_button_event, owner_mgr=self, btn_led_map=bled_map)
                    w.start_thread()
                    assigned[idx] = w

            # 4. Cerrar únicamente los workers eliminados
            for old_w in remaining:
                old_w.close()

            self.workers = [w for w in assigned if w is not None]

    def update_button_map(self, new_map: dict[str, str]) -> None:
        self.config["button_map"] = new_map
        for w in self.workers:
            with w.lock:
                w.button_map = new_map
                w.bmode_sent = False
        save_config(self.config)

    def update_btn_led_map(self, new_map: dict) -> None:
        self.config["btn_led_map"] = new_map
        for w in self.workers:
            with w.lock:
                w.btn_led_map = new_map
                w.bled_sent = False
        save_config(self.config)

    def resend_btn_led_map(self) -> None:
        for w in self.workers:
            with w.lock:
                w.bled_sent = False

    def pause_port(self, port: str, paused: bool) -> None:
        port_u = port.strip().upper()
        for w in self.workers:
            if w.cfg.get("port", "").strip().upper() == port_u:
                w.set_paused(paused)

    def _build_sim_fields(self) -> list[str]:
        import math
        fields = ["0"] * 57
        now = time.time()
        dt = max(0.0, min(0.2, now - self._last_sim_tick))
        self._last_sim_tick = now
        with self.lock:
            if self.sim_values.get("sim_fly", 0.0) >= 0.5:
                spd_ms = self.sim_values["speed_kmh"] / 3.6
                hdg_rad = math.radians(self.sim_values["heading"])
                self.sim_values["global_x"] += math.sin(hdg_rad) * spd_ms * dt
                self.sim_values["global_z"] += math.cos(hdg_rad) * spd_ms * dt
                if self.sim_values["global_x"] < 500.0 or self.sim_values["global_x"] > 15700.0 or self.sim_values["global_z"] > 7000.0 or self.sim_values["global_z"] < -39500.0:
                    self.sim_values["heading"] = (self.sim_values["heading"] + 90.0) % 360.0
            sv = dict(self.sim_values)
        fields[3] = f"{sv['speed_kmh'] / 3.6:.3f}"
        fields[4] = f"{sv['alt_agl'] + 50.0:.3f}"
        fields[5] = f"{sv['pitch']:.3f}"
        fields[6] = f"{sv['roll']:.3f}"
        fields[7] = f"{sv['heading']:.3f}"
        fields[17] = f"{sv['throttle_pct'] / 100.0:.3f}"
        fields[24] = "10000000"
        fields[25] = f"{sv.get('fuel_pct', 82.0) * 10.0:.1f}"
        fields[26] = "1000.0"
        fields[36] = f"{sv['gear']:.0f}"
        fields[37] = f"{sv['park']:.0f}"
        fields[38] = f"{sv.get('vtol', 0.0) / 100.0:.3f}"
        fields[39] = fields[3]
        fields[40] = f"{(sv['speed_kmh'] / 3.6) / 340.29:.3f}"
        fields[41] = f"{sv['alt_agl']:.3f}"
        fields[45] = "340.29"
        fields[47] = f"{sv['global_x']:.2f}"
        fields[48] = f"{sv['global_z']:.2f}"
        fields[49] = fields[3]
        fields[50] = "0.0"
        fields[51] = "-40500.0"
        fields[52] = "16200.0"
        fields[53] = "48600.0"
        fields[55] = f"{sv.get('wow', 0.0):.0f}"
        # Contactos de ejemplo para el simulador: Jugador Aire, Avión IA, Jugador Tierra, Unidades Tierra
        ang = now * 0.4
        px = sv["global_x"] + math.cos(ang) * 1400.0
        pz = sv["global_z"] + math.sin(ang) * 1400.0
        phdg = (math.degrees(math.atan2(-math.sin(ang), math.cos(ang))) + 360.0) % 360.0
        fields[56] = (
            f"PA,{px:.0f},{pz:.0f},{phdg:.0f};"
            f"A,{sv['global_x']-2100:.0f},{sv['global_z']+1800:.0f},135;"
            f"Q,{sv['global_x']-800:.0f},{sv['global_z']-1400:.0f},45;"
            f"G,{sv['global_x']+900:.0f},{sv['global_z']-1200:.0f},0"
        )
        return fields

    def get_active_fields(self) -> list[str] | None:
        if self.sim_enabled:
            return self._build_sim_fields()
        with self.lock:
            return self.latest_fields

    def _udp_listener(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((UDP_IP, UDP_PORT))
        except OSError as e:
            with self.lock:
                self.udp_error = f"Error UDP {UDP_PORT}: {e}"
            sock.close()
            return
        sock.settimeout(0.5)
        while not self.stop_event.is_set():
            try:
                data, _ = sock.recvfrom(4096)
                fields = data.decode(errors="ignore").strip().split("|")
                if len(fields) >= 42:
                    with self.lock:
                        self.latest_fields = fields
                        self.packet_count += 1
                        self.last_packet_time = time.time()
            except socket.timeout:
                continue
            except Exception as e:
                with self.lock:
                    self.udp_error = f"Error UDP: {e}"
        sock.close()

    def stop(self) -> None:
        self.stop_event.set()
        try:
            self._cam_cmd_sock.close()
        except Exception:
            pass
        for w in list(self.workers):
            w.close()

# ✈️ Simple Planes2 CockpitMaker v2.0.0

Suite de escritorio unificada para diseñar, soldar, programar, calibrar y conectar **Button Boxes USB HID** y módulos de **telemetría en tiempo real** para **SimplePlanes 2**.

> Creado por **Alumexbg15**

## ⬇️ Descarga e instalación fácil para Windows (Todo-en-uno, sin instalar Python)

Elige la opción que prefieras (ambas incluyen Python, librerías, `arduino-cli`, perfiles y el plugin de SP2):

1. **Instalador clásico de Windows (Recomendado — crea acceso directo en el Escritorio y Menú Inicio):**  
   👉 **[Descargar SimplePlanes2CockpitMaker_Setup_v2.0.0.exe](https://github.com/alumexbg15/SimplePlanes2CockpitMaker/releases/download/v2.0.0/SimplePlanes2CockpitMaker_Setup_v2.0.0.exe)**  
   *(También está incluido dentro de la carpeta [`Ejecutable/`](Ejecutable/) si descargas el repositorio como ZIP).*

2. **Versión portátil (sin instalar, solo doble clic):**  
   👉 **[Descargar SP2_CockpitMaker_Portable.exe (v2.0.0)](https://github.com/alumexbg15/SimplePlanes2CockpitMaker/releases/download/v2.0.0/SP2_CockpitMaker_Portable.exe)**

> Todos los archivos están disponibles en la pestaña **[Releases](https://github.com/alumexbg15/SimplePlanes2CockpitMaker/releases/tag/v2.0.0)** a la derecha de GitHub.

---

## 📸 Capturas de pantalla

| Inicio y Asistente SP2 | Multi-Controlador & Telemetría |
| :---: | :---: |
| ![Inicio](docs/screenshots/home.png) | ![Telemetría](docs/screenshots/telemetry.png) |

| Panel de Luces (Botón → LED WS2812) | Diseñador de Circuito |
| :---: | :---: |
| ![Panel de Luces](docs/screenshots/lights.png) | ![Diseñador](docs/screenshots/circuit.png) |

| Plantilla de Soldadura con Zoom | Programador de Firmware Unificado |
| :---: | :---: |
| ![Soldadura](docs/screenshots/pinout.png) | ![Firmware](docs/screenshots/firmware.png) |

### Calibración de Ejes en Tiempo Real (EEPROM)
![Calibración](docs/screenshots/calibration.png)

---

## ✨ Características principales

- **Asistente de instalación SimplePlanes 2**: instala y configura automáticamente BepInEx 6 + plugin de telemetría UDP (`NethTelemetry`).
- **Multi-Controlador de telemetría en vivo**:
  - Soporte simultáneo para múltiples placas Arduino / ESP32-S3.
  - Pantallas **TFT redondas 1.28" GC9A01A** (mapa en tiempo real, horizonte artificial PFD, radar y cámara).
  - Displays numéricos **TM1637 (6 dígitos)**, **tiras LED WS2812**, **servos**, y hasta **4 ventiladores PWM / HW-095** controlados por velocidad y dirección del viento.
  - **Panel de luces** para vincular cada LED a botones físicos o variables de telemetría.
- **Diseñador de Circuito y Plantilla de Soldadura**:
  - Asignación visual pin a pin de botones, ejes analógicos, encoders, tiras LED, pantallas y ventiladores.
  - **Visor interactivo de Pinouts con Zoom y Paneo** (rueda del ratón, arrastrar y ventana ampliada) para las 4 placas soportadas.
- **Calibración Hardware en EEPROM**:
  - Ajusta el recorrido real de cualquier potenciómetro (`Auto-Rango`, `📍Mín / 📍Máx` o por grados `Pot° → Útil°`, p.ej. `300° → 90°`) + inversión de eje.
  - Guarda los límites directamente en la **EEPROM de la placa** para que Windows (`joy.cpl`) y cualquier juego detecten el `0%–100%` nativamente incluso con la app cerrada.
- **Interfaz adaptable**: barra lateral retráctil a iconos grandes (`82 px`) u ocultable (`☰`) para cualquier resolución de pantalla.

---

## 🔧 Placas soportadas

- **Arduino Leonardo R3** (ATmega32U4 — USB HID nativo + EEPROM)
- **Arduino Pro Micro** (ATmega32U4 5V 16MHz — USB HID nativo + EEPROM)
- **ESP32-S3 DevKitC-1** (USB HID nativo + TFT SPI + WS2812)
- **ESP32-S3 SuperMini** (USB HID nativo + TFT SPI + WS2812 + botones traseros)

---

## 🧰 Lista de materiales (BOM)

### Microcontroladores
- **Arduino Pro Micro (ATmega32U4, 5V 16 MHz)** — ejes analógicos, ventilador PWM y botoneras compactas.
- **Arduino Leonardo R3 (ATmega32U4)** — botoneras completas con más pines digitales/analógicos.
- **ESP32-S3 SuperMini** y/o **ESP32-S3 DevKitC-1** — Botonera 3.0 TFT (USB HID + pantalla redonda + WS2812).

### Controles e interruptores
- **Potenciómetros lineales rotativos WH148 5 kΩ (B5K, eje 15 mm, 300°)** con perillas.
- **Interruptores fijos (toggle ON-OFF)** y **pulsadores momentáneos**.
- **Encoders rotativos incrementales** (con pulsador SW opcional).

### Pantallas, LEDs y actuadores
- **Pantalla TFT redonda 1.28" SPI (GC9A01A, 240×240, 3.3V)**.
- **Displays LED de 6 dígitos (TM1637)**.
- **Tira / LEDs RGB direccionables WS2812 / WS2812B (5V)** + resistencia **330 Ω** en `DIN`.
- **LEDs individuales 5 mm** + resistencias **220 Ω**.
- **Ventilador de PC PWM de 4 hilos (12V)** + **fuente 12V** (masa `GND` común con el Arduino, señal PWM directa a Pin 9).
- *(Opcional)* Módulo **HW-095 / L298N** (motores DC de 2 hilos) y **servos 5V (SG90 / MG996R)**.

### Cableado y montaje
- Cable flexible **26–28 AWG**, cables Dupont, tiras de pines macho/hembra.
- Estaño con flux (`0.6–0.8 mm`), funda termorretráctil (`2–3 mm`), cables USB de datos y hub USB alimentado.

---

## 🚀 Descarga e instalación

### Opción 1 — Ejecutable portátil (Recomendado)
1. Ve a la pestaña **[Releases](../../releases)** de este repositorio.
2. Descarga `SP2_CockpitMaker_Portable.exe`.
3. Colócalo en una carpeta (por ejemplo `C:\SP2_CockpitMaker\`) y ejecútalo. No requiere instalar Python.

### Opción 2 — Ejecutar o compilar desde código fuente
```powershell
pip install -r requirements.txt
python sp2_cockpitmaker_app.py
```
Para compilar el ejecutable portátil (colocando antes `arduino-cli.exe` en `bin/`):
```powershell
python -m PyInstaller --noconfirm sp2_cockpitmaker_portable.spec
```

---

## 🙏 Agradecimientos y Créditos

- **[NethLogger](https://github.com/nethereal/NethLogger)** (por **[@nethereal](https://github.com/nethereal)**): un agradecimiento especial a este proyecto, ya que su telemetría para SimplePlanes 2 nos ha ayudado y servido de inspiración/base para hacer posible **Simple Planes2 CockpitMaker**.
- **[BepInEx](https://github.com/BepInEx/BepInEx)**: framework de plugins para juegos Unity.
- **[ArduinoJoystickLibrary](https://github.com/MHeironimus/ArduinoJoystickLibrary)** (por MHeironimus): librería USB HID para Arduino Leonardo / Pro Micro.

---

## 📄 Licencia (Uso Personal — Prohibido el Uso Comercial)

Este proyecto se distribuye bajo licencia **[Creative Commons BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.es)** (ver [LICENSE](LICENSE)):

- ✅ **Permitido:** descargar, usar gratuitamente, estudiar, modificar y compartir mejoras para proyectos personales o educativos, citando a **Alumexbg15** y manteniendo la misma licencia.
- 🚫 **Prohibido comercializar:** no se permite vender, revender, incluir en productos/kits comerciales ni monetizar este software, sus firmwares o derivados sin autorización expresa por escrito de **Alumexbg15**.

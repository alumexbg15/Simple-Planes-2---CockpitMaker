# Ecosistema Button Box - Arduino Leonardo R3 (ATmega32U4)

Versión especializada y adaptada para la placa **Arduino Leonardo R3**, diseñada para simulación de carreras y vuelo (Assetto Corsa, iRacing, ACC, MSFS, etc.).

---

## 📸 Diagrama de Pinout y Referencia de Hardware

A continuación se muestra la distribución oficial de pines del **Arduino Leonardo R3 (ATmega32U4)** utilizada para planificar el conexionado sin conflictos de pines:

![Arduino Leonardo R3 Pinout](docs/pinout_leonardo_r3.png)

---

## 📌 Especificaciones del Hardware

* **Microcontrolador:** ATmega32U4 a 16 MHz (USB nativo HID Joystick sin necesidad de flasheo adicional ni chips puente).
* **Sliders / Ejes Analógicos (4 canales):** Potenciómetros lineales o rotativos en pines `A0`, `A1`, `A2`, `A3` con filtro digital EMA antiruido.
* **Rotary Encoders (6 unidades):** Señales A y B conectadas a pines `D2` hasta `D13` (12 pines digitales directos, aprovechando las interrupciones hardware en D2, D3 y D7).
* **Pulsadores de Encoder (6 switches SW):** Configuración en matriz `2x3` sobre 5 pines libres (`D0`, `D1`, `A4`, `A5` y `D14 / MISO ICSP`).

---

## 🔌 Tabla Maestra de Conexiones

### 1. Sliders Analógicos (4 Potenciómetros)

| Componente | Pin Arduino Leonardo | Eje Joystick Windows | Función / Asignación | Alimentación |
| :--- | :---: | :---: | :---: | :---: |
| **Slider 1** | **A0** (D18) | Eje X | Freno de mano / Mezcla / Eje 1 | VCC (5V) y GND |
| **Slider 2** | **A1** (D19) | Eje Y | Reparto de frenada / Eje 2 | VCC (5V) y GND |
| **Slider 3** | **A2** (D20) | Eje Rx | Control de tracción / Eje 3 | VCC (5V) y GND |
| **Slider 4** | **A3** (D21) | Eje Ry | ABS / Flaps / Eje 4 | VCC (5V) y GND |

> [!TIP]
> Los extremos de todos los potenciómetros se conectan en paralelo a **5V** y **GND** de la placa. El pin central (cursor) se conecta al pin analógico asignado.

---

### 2. Rotativos / Encoders (Giro A / B)

| Encoder | Pin Señal A | Pin Señal B | Botón Virtual CW (Giro Derecha) | Botón Virtual CCW (Giro Izquierda) | Notas de Interrupción |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Encoder 1** | **D2** | **D3** | Botón 6 | Botón 7 | **INT1 / INT0** (Hardware Interrupts) |
| **Encoder 2** | **D4** | **D5** | Botón 8 | Botón 9 | E/S Digital Cuadratura |
| **Encoder 3** | **D6** | **D7** | Botón 10 | Botón 11 | **INT4** en Pin D7 |
| **Encoder 4** | **D8** | **D9** | Botón 12 | Botón 13 | E/S Digital Cuadratura |
| **Encoder 5** | **D10** | **D11** | Botón 14 | Botón 15 | E/S Digital Cuadratura |
| **Encoder 6** | **D12** | **D13** | Botón 16 | Botón 17 | E/S Digital Cuadratura |

> [!NOTE]
> Cada encoder requiere conectar su terminal común (`C` o `GND`) a la masa (`GND`) de la placa. Las resistencias internas `INPUT_PULLUP` del microcontrolador están activadas en el firmware.

---

### 3. Pulsadores de Encoders (Matriz 2x3 = 6 Botones)

Para conectar los 6 pulsadores utilizando únicamente 5 pines sin conflictos con los encoders ni con los sliders analógicos, se utiliza una matriz de **2 Filas** y **3 Columnas**:

#### Asignación de Pines de la Matriz:
* **Fila 0 (Row 0):** `D0` (Pin digital 0 / RX)
* **Fila 1 (Row 1):** `D1` (Pin digital 1 / TX)
* **Columna 0 (Col 0):** `A4` (Pin analógico A4 en modo digital)
* **Columna 1 (Col 1):** `A5` (Pin analógico A5 en modo digital)
* **Columna 2 (Col 2):** `D14` (Pin 1 / MISO del conector ICSP de 6 pines)

#### Mapa de Cruces de la Matriz:

| Botón Físico | Fila (Salida) | Columna (Entrada Pull-up) | Botón Joystick Windows |
| :--- | :---: | :---: | :---: |
| **SW Encoder 1** | **D0** (Fila 0) | **A4** (Columna 0) | **Botón 0** |
| **SW Encoder 2** | **D0** (Fila 0) | **A5** (Columna 1) | **Botón 1** |
| **SW Encoder 3** | **D0** (Fila 0) | **D14 (MISO)** (Columna 2) | **Botón 2** |
| **SW Encoder 4** | **D1** (Fila 1) | **A4** (Columna 0) | **Botón 3** |
| **SW Encoder 5** | **D1** (Fila 1) | **A5** (Columna 1) | **Botón 4** |
| **SW Encoder 6** | **D1** (Fila 1) | **D14 (MISO)** (Columna 2) | **Botón 5** |

> [!IMPORTANT]
> **Esquema de conexión de la matriz:**
> Cada pulsador SW tiene 2 terminales. Un terminal se conecta a su respectiva **Fila** y el otro a su respectiva **Columna**. Opcionalmente, para permitir pulsaciones múltiples simultáneas sin efecto fantasma (ghosting), se puede colocar un diodo `1N4148` en serie con cada pulsador (ánodo hacia la fila, cátodo hacia el pulsador/columna).

---

## ⚡ Conector ICSP del Arduino Leonardo

Para acceder al pin **D14 (MISO)**:

```text
    Conector ICSP (Vista superior):
        [1] MISO (D14)  [2] VCC (+5V)
        [3] SCK         [4] MOSI
        [5] RESET       [6] GND
```

El Pin 1 (esquina superior izquierda marcada habitualmente con un punto o triángulo en la serigrafía) corresponde a **D14**.

---

## 💻 Compilación y Grabación

### Opción A: Con PlatformIO (Recomendada)

1. Abre esta carpeta en **VS Code** con la extensión **PlatformIO IDE** instalada.
2. Compila el proyecto:
   ```bash
   pio run
   ```
3. Conecta tu Arduino Leonardo mediante cable USB y grábalo:
   ```bash
   pio run -t upload
   ```

### Opción B: Con Arduino IDE / Arduino CLI

1. Abre el archivo `firmware_leonardo_r3/firmware_leonardo_r3.ino` en el Arduino IDE.
2. Asegúrate de tener instalada la librería **Joystick by Matthew Heironimus** (`Sketch -> Include Library -> Manage Libraries...`).
3. Selecciona la placa: **Tools -> Board -> Arduino Leonardo**.
4. Selecciona el puerto COM correspondiente y pulsa **Upload**.

---

## 📡 Protocolo de Telemetría Serie

El firmware transmite periódicamente a través del puerto serie USB nativo a **115200 baudios** una trama a ~40 Hz con el formato:

```text
DATA:s1,s2,s3,s4,b1,b2,b3,b4,b5,b6,enc1,enc2,enc3,enc4,enc5,enc6
```

Donde:
* `s1, s2, s3, s4`: Valores analógicos suavizados (0 a 1023).
* `b1 .. b6`: Estado binario de los 6 pulsadores de la matriz (1 = pulsado, 0 = reposo).
* `enc1 .. enc6`: Posiciones virtuales de los encoders (0 a 250, centrado en 125).

Esta trama es 100% compatible con la app de calibración y visualización del ecosistema.

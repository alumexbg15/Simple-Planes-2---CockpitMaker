# 🛠️ Manual de Construcción Paso a Paso — Ecosistema Button Box & Telemetría SP2 (`SP2_CockpitMaker`)

Este manual explica con diagramas eléctricos codificados por color, fotografías de referencia, pinouts y tablas de cableado cómo construir, soldar, programar y calibrar **cada parte** del ecosistema **SP2_CockpitMaker**.

---

## 🎨 Código de Colores Eléctrico Estándar (Obligatorio en todo el montaje)

Para evitar errores de polaridad, cortocircuitos o cruces de señales, utiliza exactamente este código de colores en todos los cables:

| Color del Cable | Función Eléctrica | Dónde se aplica |
| :---: | :--- | :--- |
| **Negro** | **`GND` (Masa común)** | Negativo de alimentación, extremos `GND` de sliders, pin central `C` de encoders, botones, tira LED, servo, displays y masa común con fuentes externas |
| **Rojo** | **`+5V` / `+3.3V` (`VCC`)** | Positivo de alimentación de sliders, tiras LED WS2812, displays TM1637, pantalla TFT (`5V` o `3V3` según placa) y servos |
| **Amarillo** | **Señal Analógica y Datos `DIN` WS2812** | Cursores centrales de los 4 sliders (`A0`–`A3`) **y** cable de datos `DIN` de las tiras LED WS2812 (`A1/15` en Nano, `D8` en Button Box 11 botones) |
| **Verde** | **Encoder Canal `A`** | Terminal `A` (CLK) de los 6 encoders rotativos (`D2, D4, D6, D8, D10, D12`) |
| **Azul** | **Encoder Canal `B`** | Terminal `B` (DT) de los 6 encoders rotativos (`D3, D5, D7, D9, D11, D13`) |
| **Naranja / Morado / Cian / Blanco** | **Señales Digitales Auxiliares** | Filas (`D0/D1`) y Columnas (`A4/A5/D14`) de la matriz 2×3, señal PWM de servo (`D9`), `DIO/CLK` de TM1637, bus SPI (`SCK/MOSI/CS/DC/RST`) y LEDs `B1..B4` |

---

## 📦 0. Visión General y Lista de Materiales (BOM)

![Kit ilustrativo de componentes del ecosistema](manual_fotos/01_kit_componentes.jpg)

> [!NOTE]
> La fotografía superior es una muestra ilustrativa del tipo de piezas. Para construir la versión completa necesitarás **6 encoders rotativos** y una tira WS2812 de **15 LEDs**.

### Arquitectura del Sistema
* **Bloque A — Button Box USB HID (`Arduino Leonardo R3` o `Pro Micro` con chip `ATmega32U4`):** Windows lo reconoce nativamente como Joystick/Gamepad USB de hasta 6 ejes y 32 botones, y además envía tramas `DATA:...` por serie (`115200 baudios`) a la app para calibración en tiempo real.
* **Bloque B — Placas de Telemetría SimplePlanes 2 (Uno o varios `Arduino Nano` / `Pro Micro`):** El plugin `NethTelemetry.dll` (BepInEx 6) envía las 47 variables del avión por UDP (`127.0.0.1:5555`). La aplicación `SP2_CockpitMaker` recibe esos datos y los reenvía por puerto serie (`115200 baudios`) a cada Arduino conectado.

### Lista de Materiales (BOM)

| Módulo | Componente | Cantidad | Notas Técnicas y Eléctricas |
| :--- | :--- | :---: | :--- |
| **Button Box (Opción A)** | Arduino Leonardo R3 o Pro Micro (`ATmega32U4`) | 1 | **Imprescindible chip ATmega32U4** (el Uno/Nano no es HID nativo) |
| | Potenciómetros deslizantes (Sliders) `10 kΩ` lineales (`B10K`) | 4 | Consumo total $\approx 2\,\text{mA}$ a `5V`. Opcional: 4× condensadores `100 nF` cerámicos si hay cables largos |
| | Encoders rotativos EC11 con pulsador integrado | 6 | 5 pines: 3 de giro (`A`, `C/GND`, `B`) + 2 de pulsador (`SW1`, `SW2`) |
| | Diodos `1N4148` (opcional para anti-ghosting) | 6 | Permiten pulsar varios botones SW a la vez sin efecto fantasma |
| **Button Box (Opción B)** | Interruptores/pulsadores NO + Tira WS2812 (11 LEDs) + R `330 Ω` | 11 + 1 + 1 | Consumo LEDs al 66% brillo $\approx 440\,\text{mA}$ máx. |
| **Telemetría Principal** | Arduino Nano (`ATmega328P`) | 1 | Con cable USB de datos |
| | Tira LED WS2812B (15 LEDs) + R `330 Ω` + Cond. `470–1000 µF` | 1 kit | `330 Ω` en línea con `DIN` (Amarillo); condensador ≥6.3V en `5V/GND` |
| | Micro Servo `SG90` / `MG90S` (0–180°) | 1 | Recomendable fuente externa `5V` (`GND` común) por picos de arranque de `500–700 mA` |
| | Displays TM1637 de **6 dígitos** (7 segmentos) | 2 | Pines `VCC`, `GND`, `DIO`, `CLK` |
| | LED 5mm + resistencia `220 Ω` | 1 | Corriente limitada a $\approx 13\,\text{mA}$ (`(5V - 2V) / 220Ω`) |
| | MOSFET canal N lógico (`IRLZ44N`) + R `220 Ω` + R `10 kΩ` + Diodo `1N4007` | 1 kit | Obligatorio si conectas ventilador/motor PWM (`M1`) |
| **Pantalla Circular** | Pantalla TFT Redonda 1.28" `GC9A01A` (240×240 SPI) + Nano | 1 + 1 | Verifica si admite `5V` o requiere `3.3V` + resistencias `1 kΩ` en SPI |
| **Botonera Serial** | 4 pulsadores + 4 LEDs 5mm + 4 resistencias `220 Ω` + Nano/Uno | 1 kit | Comunicación bidireccional `BTN:x` y `B1..B4` |

---

## 🎛️ Parte 1 — Construcción del Button Box (Arduino Leonardo R3 / Pro Micro)

### Diagramas de Pinout de Referencia

| Arduino Leonardo R3 | Arduino Pro Micro |
| :---: | :---: |
| ![Pinout Arduino Leonardo R3](pinout_leonardo_r3.png) | ![Pinout Arduino Pro Micro](../sources/graphics/pinout_promicro.png) |

---

### Opción A: Button Box Completo (4 Sliders + 6 Encoders + Matriz 2×3)

Esta configuración corresponde al perfil **`circuito_Leonardo_R3.json`** y al firmware `version_leonardo_r3/firmware_leonardo_r3/firmware_leonardo_r3.ino`.

#### Paso 1.1 — Sliders Analógicos (`A0`–`A3`) y 6 Encoders Rotativos (`D2`–`D13`)

![Esquema de cableado de Sliders y 6 Encoders en Arduino Leonardo R3](manual_fotos/02_cableado_sliders_encoders.png)

1. **Buses de alimentación:** Conecta el pin **`5V`** del Arduino al bus **Rojo** (solo para los sliders) y **`GND`** al bus **Negro** común (sliders + común `C` de los 6 encoders).
2. **Sliders (`10 kΩ` lineales):**
   * Mide antes con el multímetro: entre los extremos debe haber `~10 kΩ` fijos, y entre `GND` y el cursor central debe variar suavemente de `0 Ω` a `10 kΩ`.
   * Si un slider sube al revés, intercambia sus cables **Rojo (`5V`)** y **Negro (`GND`)**.
   * Si el cableado supera los 30 cm, puedes soldar un condensador cerámico de `100 nF` entre cada pin `A0..A3` y `GND` para estabilizar aún más el ADC.

| Slider | Extremo 1 (Rojo) | Cursor Central (Amarillo) | Extremo 2 (Negro) | Eje Windows HID |
| :--- | :---: | :---: | :---: | :---: |
| **Slider 1** | Bus `5V` (Rojo) | Pin **`A0`** (Amarillo) | Bus `GND` (Negro) | Eje `X` |
| **Slider 2** | Bus `5V` (Rojo) | Pin **`A1`** (Amarillo) | Bus `GND` (Negro) | Eje `Y` |
| **Slider 3** | Bus `5V` (Rojo) | Pin **`A2`** (Amarillo) | Bus `GND` (Negro) | Eje `Rx` |
| **Slider 4** | Bus `5V` (Rojo) | Pin **`A3`** (Amarillo) | Bus `GND` (Negro) | Eje `Ry` |

3. **Encoders Rotativos (`EC11` de 5 pines, lado de 3 pines):**
   * El **pin central (`C`)** va al bus **`GND` (Negro)**.
   * Los terminales exteriores **`A` (Verde)** y **`B` (Azul)** van a `D2`–`D13` con `INPUT_PULLUP` interno activado (`~20–50 kΩ`).
   * *Nota:* Si usas módulos encoder con PCB (tipo `KY-040`) que incluyen resistencias pull-up a un pin `+`, conecta ese pin `+` a **`5V` (Rojo)**; si son encoders EC11 sin PCB, NO necesitan `5V`. Si un encoder gira al revés, intercambia sus cables **Verde (`A`)** y **Azul (`B`)**.

| Encoder | Señal `A` (Verde) | Señal `B` (Azul) | Común `C` (Negro) | Botones HID (CW / CCW) |
| :--- | :---: | :---: | :---: | :---: |
| **Encoder 1** | **`D2`** *(INT1)* | **`D3`** *(INT0)* | `GND` (Negro) | Botón 6 / Botón 7 |
| **Encoder 2** | **`D4`** (Verde) | **`D5`** (Azul) | `GND` (Negro) | Botón 8 / Botón 9 |
| **Encoder 3** | **`D6`** (Verde) | **`D7`** *(INT4)* | `GND` (Negro) | Botón 10 / Botón 11 |
| **Encoder 4** | **`D8`** (Verde) | **`D9`** (Azul) | `GND` (Negro) | Botón 12 / Botón 13 |
| **Encoder 5** | **`D10`** (Verde) | **`D11`** (Azul) | `GND` (Negro) | Botón 14 / Botón 15 |
| **Encoder 6** | **`D12`** (Verde) | **`D13`** (Azul) | `GND` (Negro) | Botón 16 / Botón 17 |

---

#### Paso 1.2 — Matriz 2×3 de Pulsadores SW con Diodos `1N4148` y Pin ICSP `D14`

![Esquema de Matriz 2x3 con diodos 1N4148 y pin ICSP D14](manual_fotos/03_matriz_2x3_icsp.png)

> [!IMPORTANT]
> **Polaridad eléctrica verificada en `firmware_leonardo_r3.ino`:**
> En el firmware, las **Columnas (`A4`, `A5`, `D14`)** están en `INPUT_PULLUP` (`+5V` en reposo) y las **Filas (`D0`, `D1`)** bajan a **`LOW` (`0V`)** durante el escaneo.
> Por lo tanto, la corriente circula desde la **Columna (`+5V`) → Pulsador → Diodo → Fila (`0V`)**:
> * La **banda negra (Cátodo)** del diodo `1N4148` **DEBE mirar hacia la FILA (`D0` o `D1`)**.
> * El extremo sin banda (**Ánodo**) se conecta hacia el **pulsador / COLUMNA (`A4`, `A5` o `D14`)**.
> *(Si invirtieras el diodo, el bloqueo inverso impediría leer la matriz).*

##### Localización del Pin `D14 (MISO)` en el Conector ICSP (Leonardo R3)
```text
Vista superior del conector ICSP (2×3 pines):
   [1] MISO (D14) ◄── Conectar Columna 2 (Morado)    [2] VCC (+5V)
   [3] SCK                                           [4] MOSI
   [5] RESET                                         [6] GND
```
*(En **Arduino Pro Micro**, el pin `14` viene directamente rotulado en el lateral de la placa).*

| Pulsador Físico | Fila — Cable Naranja (Cátodo del diodo aquí) | Columna — Cable Morado (`INPUT_PULLUP`) | Botón Windows HID |
| :--- | :---: | :---: | :---: |
| **SW Encoder 1** | **`D0`** (Fila 0) | **`A4`** (Columna 0) | Botón 0 |
| **SW Encoder 2** | **`D0`** (Fila 0) | **`A5`** (Columna 1) | Botón 1 |
| **SW Encoder 3** | **`D0`** (Fila 0) | **`D14 / MISO`** (Columna 2) | Botón 2 |
| **SW Encoder 4** | **`D1`** (Fila 1) | **`A4`** (Columna 0) | Botón 3 |
| **SW Encoder 5** | **`D1`** (Fila 1) | **`A5`** (Columna 1) | Botón 4 |
| **SW Encoder 6** | **`D1`** (Fila 1) | **`D14 / MISO`** (Columna 2) | Botón 5 |

> [!WARNING]
> **Precaución en carga USB:** No mantengas pulsado ningún botón de la matriz mientras flasheas el Arduino, ya que `D0` y `D1` son `RX1/TX1`.

---

### Opción B: Button Box de 11 Botones + LEDs WS2812 (`firmware_11btn_ws2812.ino`)

![Esquema de 11 Botones y Tira LED WS2812](manual_fotos/08_botonera_11btn_ws2812.png)

1. Conecta un terminal de cada uno de los **11 switches** al bus **`GND` (Negro)**.
2. Conecta el otro terminal de cada switch a los pines **`D2, D3, D4, D5, D6, D7, D9, D10, D11, D12, D13`** (el pin `D8` queda reservado para la tira LED).
3. Conecta la tira de **11 LEDs WS2812**:
   * `5V` → **`5V` (Rojo)**.
   * `GND` → **`GND` (Negro)**.
   * `DIN` → resistencia **`330 Ω`** → Pin **`D8` (Amarillo)**.
4. *Nota eléctrica:* Con 11 LEDs a brillo `170` (~66%), el pico máximo en color puro ronda `~220–440 mA`, dentro del límite de 500 mA de USB 2.0. Si amplías la tira, usa fuente externa de `5V` con **`GND` común (Negro)**.

---

## 📡 Parte 2 — Módulo Principal de Telemetría SP2 (`NethTelemetry.ino`)

![Esquema eléctrico completo del módulo de telemetría Arduino Nano](manual_fotos/04_telemetria_nano_modulos.png)

Este módulo utiliza **`sketches_telemetria/NethTelemetry/NethTelemetry.ino`** en un **Arduino Nano** (o Uno/Pro Micro). La app envía `CFG:...` al conectar, permitiendo cambiar pines desde *Multi-Arduino* sin recompilar.

### Tabla Eléctrica de Conexiones por Defecto

| Canal | Componente | Pin Arduino Nano | Código de Color y Protecciones Eléctricas |
| :---: | :--- | :---: | :--- |
| **`L1`** | Tira LED WS2812 (15 LEDs) | **`15` (`A1`)** | **`5V` (Rojo)**, **`GND` (Negro)**, **`DIN` (Amarillo)** con resistencia **`330 Ω`** en serie + condensador **`470–1000 µF`** entre `5V` y `GND`. *(15 LEDs en verde $\approx 180\,\text{mA}$, seguro por USB; en blanco total $\approx 900\,\text{mA}$ exige fuente `5V` externa)* |
| **`S1`** | Micro Servo `SG90` (0–180°) | **`D9`** *(PWM)* | Señal (**Naranja**) a `D9`; **`VCC` (Rojo)** a fuente `5V` externa recomendada; **`GND` (Negro)** común entre fuente externa y Nano *(evita resets del Nano por picos de corriente del motor)* |
| **`M1`** | Ventilador / Motor PWM | **`D10`** *(PWM)* | **NUNCA directo al pin.** `D10` → R `220 Ω` → Gate MOSFET `IRLZ44N` (+ R `10 kΩ` pull-down a **`GND` Negro**); Source → **`GND` (Negro)**; Drain → `-` motor; `+` motor → `+5V/+12V` (**Rojo**) + diodo `1N4007` en antiparalelo |
| **`B1`** | LED Indicador | **`D7`** | `D7` → R **`220 Ω`** → Ánodo LED (+) → Cátodo (-) a **`GND` (Negro)** |
| **`D1`** | Display TM1637 #1 (6 dígitos) | `DIO = D3`, `CLK = D4` | `VCC` → **`5V` (Rojo)**, `GND` → **`GND` (Negro)**, `DIO` (**Naranja**), `CLK` (**Morado**) |
| **`D2`** | Display TM1637 #2 (6 dígitos) | `DIO = D5`, `CLK = D6` | `VCC` → **`5V` (Rojo)**, `GND` → **`GND` (Negro)**, `DIO` (**Naranja**), `CLK` (**Morado**) |

---

## 🧭 Parte 3 — Pantalla TFT Redonda 1.28" (`TFT_Redonda_128.ino`)

![Esquema de conexión SPI pantalla TFT GC9A01A con Arduino Nano](manual_fotos/05_pantalla_tft_redonda.png)

| Pin en GC9A01A | Función | Pin Arduino Nano | Color / Nota Eléctrica |
| :--- | :--- | :---: | :--- |
| **`VCC`** | Alimentación | **`5V`** *(o `3V3`)* | **Rojo** *(si el módulo no trae regulador 3.3V integrado en la parte trasera, usar **`3V3`** y resistencias `1 kΩ` en las 5 líneas SPI)* |
| **`GND`** | Masa común | **`GND`** | **Negro** |
| **`SCL`** *(SCK)* | Reloj SPI | **`D13`** | **Morado** |
| **`SDA`** *(MOSI)* | Datos SPI | **`D11`** | **Cian** |
| **`CS`** | Chip Select | **`D10`** | **Morado** |
| **`DC`** | Data / Command | **`D8`** | **Naranja** |
| **`RST`** *(RES)* | Reset | **`D9`** | **Blanco** |

---

## 🔁 Parte 4 — Botonera Bidireccional Serial (`Botonera_Ejemplo.ino`)

![Esquema de Botonera Bidireccional Serial en Arduino Nano](manual_fotos/07_botonera_serial.png)

| Elemento | Pin Arduino Nano/Uno | Conexión Eléctrica |
| :--- | :---: | :--- |
| **Botones 1..4** (`BTN:1`..`BTN:4`) | **`D2, D3, D4, D5`** (Naranja) | Un extremo al pin digital (`INPUT_PULLUP`), el otro al bus **`GND` (Negro)** |
| **LEDs 1..4** (`B1`..`B4`) | **`D6, D7, D8, D9`** (Blanco) | Pin → Resistencia **`220 Ω`** → Ánodo LED (+) → Cátodo (-) al bus **`GND` (Negro)** |

---

## 🧰 Parte 5 — Montaje Mecánico, Carcasa y Buenas Prácticas

![Ejemplo de ensamblaje final en caja de cockpit](manual_fotos/06_ensamblaje_final_cockpit.jpg)

1. **Prueba en protoboard primero:** Verifica cada bloque con la app antes de soldar en la carcasa definitiva.
2. **Mecanizado del panel frontal:** Taladros de encoders `Ø 7 mm`; ranuras de sliders `2–3 mm` con tornillos `M2/M3`.
3. **Soldadura limpia y aislamiento:** Estaña a `~320–350 °C` y cubre cada unión de sliders, diodos y resistencias con **funda termorretráctil**.
4. **Alimentación y masas comunes:** Si utilizas fuentes externas de `5V` o `12V` para tiras LED largas, servos o ventiladores, **une siempre su cable `GND` (Negro) con el `GND` del Arduino**; sin referencia de masa común, las señales de control (`DIN`, PWM) no funcionan o fallan erráticamente.
5. **Hub USB alimentado:** Recomendado si conectas el Button Box + varios Arduinos de telemetría simultáneamente.

---

## 💻 Parte 6 — Puesta en Marcha de Software, Plugin SP2 y Calibración

1. **Instalar Plugin y Entorno (`🏠 Inicio & Setup SP2`):**
   * Cierra SimplePlanes 2, pulsa **Auto-detectar** y haz clic en **🚀 Instalar / Actualizar Plugin en SimplePlanes 2** (`BepInEx 6 + NethTelemetry.dll`).
   * Pulsa **⚙️ Instalar / Reparar Entorno Arduino Automáticamente** (`arduino-cli`, core `arduino:avr` y librerías).
2. **Cargar Circuito (`🛠️ Diseñar Circuito`):**
   * Para la Opción A completa, carga **`Leonardo_R3`** y revisa la **🔌 Plantilla Soldadura**.
3. **Grabar Firmware (`💻 Firmware Unificado`):**
   * Selecciona el firmware, tu placa (`Arduino Leonardo R3`, `Pro Micro` o `Arduino Nano` / `Old Bootloader`) y su puerto `COM`.
4. **Calibración y Simulador de Prueba:**
   * En **🎛️ Calibración**, verifica que los 4 sliders recorren `0.00–1.00`, que los 6 encoders giran en la dirección correcta y que los 6 pulsadores SW responden sin rebotes.
   * En **📡 Multi-Arduino**, activa el **🧪 Simulador de Prueba** para probar WS2812, servo, displays TM1637, botón serial y pantalla TFT sin abrir el juego.

---

## 🔍 Resolución Rápida de Problemas Eléctricos y Software

| Síntoma | Causa Probable | Solución |
| :--- | :--- | :--- |
| Ningún botón de la matriz 2×3 funciona (con diodos) | Diodos `1N4148` soldados al revés | La **banda negra (cátodo)** debe mirar hacia las **Filas (`D0/D1`)** |
| Error al grabar Arduino Nano (`stk500_getsync`) | Bootloader antiguo en placa clon | Selecciona `Arduino Nano (Old Bootloader)` |
| Tira WS2812 parpadea o muestra colores aleatorios | Falta resistencia `330 Ω`, falta `GND` común o fallo en `DIN` | Verifica `R 330 Ω` en cable **Amarillo (`DIN`)** y `GND` (**Negro**) compartido |
| El Servo tiembla o reinicia el Nano | Pico de corriente por USB | Alimenta el servo con fuente `5V` externa (**Rojo**) compartiendo **`GND` (Negro)** |
| Un Slider sube al revés o oscila | Cables `5V`/`GND` invertidos o cursor suelto | Invierte Rojo/Negro del slider o revisa continuidad con multímetro |
| Un Encoder cuenta al revés | Pines `A` y `B` intercambiados | Intercambia los cables **Verde (`A`)** y **Azul (`B`)** de ese encoder |

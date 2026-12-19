/*
  =============================================================================
  ECOSISTEMA BUTTON BOX - FIRMWARE ARDUINO LEONARDO R3 (ATmega32U4)
  =============================================================================
  Hardware Soportado:
    - 4 Sliders Analógicos (Potenciómetros lineales / rotativos)
    - 6 Rotary Encoders (Giro Cuadratura A/B)
    - 6 Pulsadores de Encoder (SW) configurados en Matriz 2x3
  
  Mapeo de Pines (Sin conflictos):
    - Sliders:
        Slider 1 -> Pin A0 (Eje X)
        Slider 2 -> Pin A1 (Eje Y)
        Slider 3 -> Pin A2 (Eje Rx)
        Slider 4 -> Pin A3 (Eje Ry)
    - Encoders (Rotor Canales A y B):
        Encoder 1 -> D2 (INT1), D3 (INT0)
        Encoder 2 -> D4, D5
        Encoder 3 -> D6, D7 (INT4)
        Encoder 4 -> D8, D9
        Encoder 5 -> D10, D11
        Encoder 6 -> D12, D13
    - Pulsadores SW (Matriz 2x3 con diodos o lectura con pull-up):
        Filas (2): D0 (Fila 0), D1 (Fila 1)
        Columnas (3): A4 (Col 0), A5 (Col 1), D14 / MISO ICSP (Col 2)
  
  Mapeo de Botones USB Gamepad (Joystick HID):
    - Botones 0 a 5:  Pulsadores de los Encoders 1 a 6 (SW1..SW6)
    - Botones 6 y 7:  Encoder 1 Giro Horario (CW) y Antihorario (CCW)
    - Botones 8 y 9:  Encoder 2 Giro Horario (CW) y Antihorario (CCW)
    - Botones 10 y 11: Encoder 3 Giro Horario (CW) y Antihorario (CCW)
    - Botones 12 y 13: Encoder 4 Giro Horario (CW) y Antihorario (CCW)
    - Botones 14 y 15: Encoder 5 Giro Horario (CW) y Antihorario (CCW)
    - Botones 16 y 17: Encoder 6 Giro Horario (CW) y Antihorario (CCW)

  Telemetría Serie (USB 115200 baudios, ~40 Hz):
    DATA:s1,s2,s3,s4,b1,b2,b3,b4,b5,b6,enc1,enc2,enc3,enc4,enc5,enc6
  =============================================================================
*/

#include <Arduino.h>
#include <Joystick.h>

// Instancia de Joystick HID: 32 botones, 0 hats, Ejes X, Y, Rx, Ry activados
Joystick_ Joystick(
  JOYSTICK_DEFAULT_REPORT_ID,
  JOYSTICK_TYPE_JOYSTICK,
  32, 0,                  // 32 botones virtuales
  true, true, false,      // Ejes X, Y habilitados (Z deshabilitado)
  true, true, false,      // Ejes Rx, Ry habilitados (Rz deshabilitado)
  false, false,           // Sin timón ni acelerador adicional
  false, false, false     // Sin acelerador, freno ni dirección
);

// =============================================================================
// CONFIGURACIÓN DE PINES
// =============================================================================

// 1. Pines Analógicos para los 4 Sliders
constexpr uint8_t SLIDER_PINS[4] = {A0, A1, A2, A3};

// 2. Pines Digitales para los 6 Encoders Rotativos (Canal A, Canal B)
constexpr uint8_t ENC_PINS[6][2] = {
  {2, 3},    // Encoder 1 (D2, D3 - INT1, INT0)
  {4, 5},    // Encoder 2 (D4, D5)
  {6, 7},    // Encoder 3 (D6, D7 - INT4)
  {8, 9},    // Encoder 4 (D8, D9)
  {10, 11},  // Encoder 5 (D10, D11)
  {12, 13}   // Encoder 6 (D12, D13)
};

// 3. Pines para la Matriz 2x3 de Pulsadores (6 Botones)
// 2 Filas (Rows): D0, D1
constexpr uint8_t MATRIX_ROWS[2] = {0, 1};
// 3 Columnas (Cols): A4, A5, D14 (Pin MISO en conector ICSP)
constexpr uint8_t MATRIX_COLS[3] = {A4, A5, 14};

// =============================================================================
// VARIABLES Y ESTADOS
// =============================================================================

// --- Sliders y Filtro de Suavizado EMA ---
int rawSliders[4] = {0, 0, 0, 0};
int filteredSliders[4] = {0, 0, 0, 0};
int lastSentSliders[4] = {-1, -1, -1, -1};
constexpr int SLIDER_DEADBAND = 2; // Umbral de rechazo de ruido eléctrico

// --- Encoders Rotativos ---
uint8_t lastEncState[6] = {0};
int encPositions[6] = {125, 125, 125, 125, 125, 125}; // Rango de calibración 0..250
unsigned long btnPulseRelease[32] = {0};               // Temporizador de liberación de pulsos
constexpr unsigned long PULSE_DURATION = 35;           // Duración del pulso de botón (ms)

// --- Matriz de Pulsadores y Debounce ---
bool buttonState[6] = {false};
bool lastRawButtonState[6] = {false};
unsigned long lastDebounceTime[6] = {0};
constexpr unsigned long DEBOUNCE_DELAY = 15; // 15 ms para eliminar rebotes mecánicos

// --- Temporizador de Telemetría Serie ---
unsigned long lastSerialTime = 0;
constexpr unsigned long SERIAL_INTERVAL = 25; // 25 ms (~40 Hz)

// =============================================================================
// DECLARACIÓN DE FUNCIONES
// =============================================================================
void actualizarSliders();
void actualizarEncoders();
void escanearMatrizPulsadores();
void procesarLiberacionPulsos();
void enviarTelemetriaSerie();

// =============================================================================
// SETUP
// =============================================================================
void setup() {
  // Inicialización de comunicación USB CDC a 115200 baudios
  Serial.begin(115200);

  // Inicialización de la librería Joystick
  Joystick.begin();
  Joystick.setXAxisRange(0, 1023);
  Joystick.setYAxisRange(0, 1023);
  Joystick.setRxAxisRange(0, 1023);
  Joystick.setRyAxisRange(0, 1023);

  // 1. Configuración de Sliders Analógicos
  for (uint8_t i = 0; i < 4; i++) {
    pinMode(SLIDER_PINS[i], INPUT);
    // Lectura inicial para estabilizar el filtro
    filteredSliders[i] = analogRead(SLIDER_PINS[i]);
  }

  // 2. Configuración de Encoders con resistencias internas PULLUP
  for (uint8_t i = 0; i < 6; i++) {
    pinMode(ENC_PINS[i][0], INPUT_PULLUP);
    pinMode(ENC_PINS[i][1], INPUT_PULLUP);
    uint8_t a = digitalRead(ENC_PINS[i][0]);
    uint8_t b = digitalRead(ENC_PINS[i][1]);
    lastEncState[i] = (a << 1) | b;
  }

  // 3. Configuración de la Matriz 2x3 de Pulsadores
  // Columnas como INPUT_PULLUP (entradas con reposo en HIGH)
  for (uint8_t c = 0; c < 3; c++) {
    pinMode(MATRIX_COLS[c], INPUT_PULLUP);
  }
  // Filas como INPUT en reposo (alta impedancia) para evitar cortocircuitos
  for (uint8_t r = 0; r < 2; r++) {
    pinMode(MATRIX_ROWS[r], INPUT);
  }
}

// =============================================================================
// LOOP PRINCIPAL
// =============================================================================
void loop() {
  actualizarSliders();
  actualizarEncoders();
  escanearMatrizPulsadores();
  procesarLiberacionPulsos();
  enviarTelemetriaSerie();
}

// =============================================================================
// 1. LECTURA Y SUAVIZADO DE SLIDERS ANALÓGICOS
// =============================================================================
void actualizarSliders() {
  for (uint8_t i = 0; i < 4; i++) {
    int raw = analogRead(SLIDER_PINS[i]);

    // Filtro EMA (Exponential Moving Average): 7/8 del valor previo + 1/8 de la muestra actual
    // Proporciona respuesta ultra-estable libre de ruido eléctrico
    filteredSliders[i] = (filteredSliders[i] * 7 + raw) / 8;

    // Aplicar banda muerta para evitar fluctuaciones en reposo
    if (abs(filteredSliders[i] - lastSentSliders[i]) > SLIDER_DEADBAND) {
      lastSentSliders[i] = filteredSliders[i];
    }
  }

  // Actualizar ejes de Joystick HID
  Joystick.setXAxis(filteredSliders[0]);
  Joystick.setYAxis(filteredSliders[1]);
  Joystick.setRxAxis(filteredSliders[2]);
  Joystick.setRyAxis(filteredSliders[3]);
}

// =============================================================================
// 2. LECTURA DE ENCODERS ROTATIVOS (DECODIFICACIÓN EN CUADRATURA)
// =============================================================================
void actualizarEncoders() {
  unsigned long now = millis();

  for (uint8_t i = 0; i < 6; i++) {
    uint8_t a = digitalRead(ENC_PINS[i][0]);
    uint8_t b = digitalRead(ENC_PINS[i][1]);
    uint8_t state = (a << 1) | b;

    if (state != lastEncState[i]) {
      uint8_t sum = (lastEncState[i] << 2) | state;

      // Código de Gray para transiciones horarias (CW) y antihorarias (CCW)
      bool cw = (sum == 0b1101 || sum == 0b0100 || sum == 0b0010 || sum == 0b1011);
      bool ccw = (sum == 0b1110 || sum == 0b0111 || sum == 0b0001 || sum == 0b1000);

      if (cw) {
        // Giro horario: incrementar posición (0..250)
        if (encPositions[i] < 250) encPositions[i] += 2;
        
        // Disparar botón virtual para CW (Botones 6, 8, 10, 12, 14, 16)
        uint8_t btnCW = 6 + (i * 2);
        Joystick.setButton(btnCW, 1);
        btnPulseRelease[btnCW] = now + PULSE_DURATION;
      } else if (ccw) {
        // Giro antihorario: decrementar posición (0..250)
        if (encPositions[i] > 0) encPositions[i] -= 2;

        // Disparar botón virtual para CCW (Botones 7, 9, 11, 13, 15, 17)
        uint8_t btnCCW = 6 + (i * 2) + 1;
        Joystick.setButton(btnCCW, 1);
        btnPulseRelease[btnCCW] = now + PULSE_DURATION;
      }

      lastEncState[i] = state;
    }
  }
}

// =============================================================================
// 3. ESCANEO DE MATRIZ 2x3 DE PULSADORES (DEBOUNCE NO BLOQUEANTE)
// =============================================================================
void escanearMatrizPulsadores() {
  unsigned long now = millis();

  for (uint8_t r = 0; r < 2; r++) {
    // Activar fila en LOW
    pinMode(MATRIX_ROWS[r], OUTPUT);
    digitalWrite(MATRIX_ROWS[r], LOW);
    delayMicroseconds(5); // Tiempo de asentamiento capacitivo

    for (uint8_t c = 0; c < 3; c++) {
      uint8_t btnIdx = (r * 3) + c; // Índices 0 a 5
      bool rawReading = (digitalRead(MATRIX_COLS[c]) == LOW);

      // Algoritmo de filtrado de rebotes (debounce)
      if (rawReading != lastRawButtonState[btnIdx]) {
        lastDebounceTime[btnIdx] = now;
      }

      if ((now - lastDebounceTime[btnIdx]) > DEBOUNCE_DELAY) {
        if (rawReading != buttonState[btnIdx]) {
          buttonState[btnIdx] = rawReading;
          // Actualizar botón virtual correspondiente en Joystick HID (Botones 0 a 5)
          Joystick.setButton(btnIdx, buttonState[btnIdx] ? 1 : 0);
        }
      }

      lastRawButtonState[btnIdx] = rawReading;
    }

    // Regresar la fila a alta impedancia (INPUT)
    pinMode(MATRIX_ROWS[r], INPUT);
  }
}

// =============================================================================
// 4. GESTIÓN DE LIBERACIÓN DE PULSOS DE ENCODERS
// =============================================================================
void procesarLiberacionPulsos() {
  unsigned long now = millis();

  // Liberar botones virtuales de giros una vez transcurrido PULSE_DURATION
  for (uint8_t b = 6; b < 18; b++) {
    if (btnPulseRelease[b] > 0 && now >= btnPulseRelease[b]) {
      Joystick.setButton(b, 0);
      btnPulseRelease[b] = 0;
    }
  }
}

// =============================================================================
// 5. ENVÍO DE TELEMETRÍA SERIE PARA LA APP DE PC
// =============================================================================
void enviarTelemetriaSerie() {
  unsigned long now = millis();

  if (now - lastSerialTime >= SERIAL_INTERVAL) {
    lastSerialTime = now;

    // Trama de datos: DATA:s1,s2,s3,s4,b1,b2,b3,b4,b5,b6,enc1,enc2,enc3,enc4,enc5,enc6
    Serial.print("DATA:");
    
    // 4 Sliders analógicos
    Serial.print(filteredSliders[0]); Serial.print(",");
    Serial.print(filteredSliders[1]); Serial.print(",");
    Serial.print(filteredSliders[2]); Serial.print(",");
    Serial.print(filteredSliders[3]); Serial.print(",");

    // 6 Pulsadores SW de la matriz 2x3
    Serial.print(buttonState[0] ? 1 : 0); Serial.print(",");
    Serial.print(buttonState[1] ? 1 : 0); Serial.print(",");
    Serial.print(buttonState[2] ? 1 : 0); Serial.print(",");
    Serial.print(buttonState[3] ? 1 : 0); Serial.print(",");
    Serial.print(buttonState[4] ? 1 : 0); Serial.print(",");
    Serial.print(buttonState[5] ? 1 : 0); Serial.print(",");

    // 6 Posiciones de Encoders rotativos
    Serial.print(encPositions[0]); Serial.print(",");
    Serial.print(encPositions[1]); Serial.print(",");
    Serial.print(encPositions[2]); Serial.print(",");
    Serial.print(encPositions[3]); Serial.print(",");
    Serial.print(encPositions[4]); Serial.print(",");
    Serial.println(encPositions[5]);
  }
}

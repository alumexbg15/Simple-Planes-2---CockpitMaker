/*
  =============================================================================
  BUTTON BOX - 11 Botones + WS2812 LEDs + HID Joystick
  =============================================================================
  Lógica:
    - Botón pulsado (LOW)  → LED correspondiente se enciende (blanco, 100%)
    - Botón suelto  (HIGH) → LED correspondiente se apaga

  Hardware:
    - Pin WS2812 : Pin 8
    - 11 switches : Pines 2,3,4,5,6,7,9,10,11,12,13
      (cada switch entre el pin y GND, usando INPUT_PULLUP)
  =============================================================================
*/

#include <Adafruit_NeoPixel.h>
#include <Joystick.h>

// --- Configuración Hardware ---
#define PIN_WS2812  8
#define NUM_LEDS   11

const int pinesBotones[NUM_LEDS] = {2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13};

// --- NeoPixel ---
Adafruit_NeoPixel tira(NUM_LEDS, PIN_WS2812, NEO_GRB + NEO_KHZ800);

// --- Color del LED cuando el botón está activo ---
#define COLOR_ON  tira.Color(255, 0, 0)  // Blanco 100%
#define COLOR_OFF tira.Color(0, 0, 0)        // Apagado

// --- HID Joystick: 11 botones, sin ejes ---
Joystick_ Joystick(
  JOYSTICK_DEFAULT_REPORT_ID,
  JOYSTICK_TYPE_GAMEPAD,
  NUM_LEDS, 0,
  false, false, false,
  false, false, false,
  false, false,
  false, false, false
);

// --- Debounce ---
const unsigned long REBOTE_MS = 20;
int  estadoEstable[NUM_LEDS];
int  ultimaLectura[NUM_LEDS];
unsigned long tCambio[NUM_LEDS];

// --- Telemetría serie para la app (~40 Hz) ---
unsigned long tUltimoSerie = 0;

// =============================================================
void setup() {
  Serial.begin(115200);

  // Inicializar tira NeoPixel — 100% de brillo
  tira.begin();
  tira.setBrightness(170);
  tira.clear();
  tira.show();

  // Inicializar HID
  Joystick.begin(false);
  delay(300);

  // Configurar pines y leer estado inicial
  unsigned long ahora = millis();
  for (int i = 0; i < NUM_LEDS; i++) {
    pinMode(pinesBotones[i], INPUT_PULLUP);
    int lectura = digitalRead(pinesBotones[i]);
    estadoEstable[i] = lectura;
    ultimaLectura[i] = lectura;
    tCambio[i] = ahora;
    Joystick.setButton(i, lectura == LOW ? 1 : 0);
  }
  Joystick.sendState();
  refrescarLeds();
}

// =============================================================
void loop() {
  unsigned long ahora = millis();
  bool huboCambio = false;

  for (int i = 0; i < NUM_LEDS; i++) {
    int lectura = digitalRead(pinesBotones[i]);

    // Detectar flanco: si la lectura cambió, reiniciar temporizador
    if (lectura != ultimaLectura[i]) {
      ultimaLectura[i] = lectura;
      tCambio[i] = ahora;
    }

    // Confirmar estado solo si lleva REBOTE_MS ms estable
    if ((ahora - tCambio[i]) >= REBOTE_MS && lectura != estadoEstable[i]) {
      estadoEstable[i] = lectura;
      Joystick.setButton(i, lectura == LOW ? 1 : 0);
      huboCambio = true;
    }
  }

  if (huboCambio) {
    Joystick.sendState();
    refrescarLeds();
  }

  // Telemetría serie para la app (no bloqueante)
  if (ahora - tUltimoSerie >= 25 && Serial && Serial.availableForWrite() >= 64) {
    tUltimoSerie = ahora;
    enviarTelemetria();
  }
}

// =============================================================
// Actualiza todos los LEDs según el estado estable de cada botón
void refrescarLeds() {
  for (int i = 0; i < NUM_LEDS; i++) {
    tira.setPixelColor(i, estadoEstable[i] == LOW ? COLOR_ON : COLOR_OFF);
  }
  tira.show();
}

// =============================================================
// Envía trama DATA: compatible con app_configurador.py
void enviarTelemetria() {
  Serial.print("DATA:0,0,0,0,");
  for (int i = 0; i < NUM_LEDS; i++) {
    Serial.print(estadoEstable[i] == LOW ? 1 : 0);
    if (i < NUM_LEDS - 1) Serial.print(",");
  }
  Serial.println(",125,125,125,125,125,125");
}

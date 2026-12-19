/*
  =============================================================================
  BUTTON BOX - 11 Botones HID + LEDs WS2812 por Telemetría (SimplePlanes 2)
  =============================================================================
  - Los 11 interruptores (pines 2..7 y 9..13) funcionan siempre como Joystick HID.
  - Los 11 LEDs WS2812 (pin 8 por defecto) se pueden configurar individualmente
    desde Multi-Arduino usando los canales B1..B11:
      * B1=1;B2=0;...  -> enciende/apaga cada LED según la telemetría del juego
      * CFG:B1=8,1,1;  -> pin=8, LED físico (1..11), color (1..7)
      * Si la app no está conectada (>4 s sin datos), los LEDs funcionan en modo
        test local (se encienden al pulsar su botón físico).
  Colores disponibles (parámetro Color 1..7 en la app):
    1 = Verde | 2 = Rojo | 3 = Azul | 4 = Amarillo | 5 = Cian | 6 = Blanco | 7 = Naranja
  =============================================================================
*/

#include <Adafruit_NeoPixel.h>
#include <Joystick.h>

// --- Configuración Hardware ---
#define DEFAULT_WS2812_PIN  8
#define NUM_LEDS           11

const int pinesBotones[NUM_LEDS] = {2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13};

Adafruit_NeoPixel tira(NUM_LEDS, DEFAULT_WS2812_PIN, NEO_GRB + NEO_KHZ800);
int pinWs2812 = DEFAULT_WS2812_PIN;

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

// --- Debounce botones + Modos HID (0=Normal, 1=Toggle Pulso, 2=Silenciado por PC) ---
const unsigned long REBOTE_MS = 20;
int  estadoEstable[NUM_LEDS];
int  ultimaLectura[NUM_LEDS];
unsigned long tCambio[NUM_LEDS];
uint8_t btnHidMode[NUM_LEDS] = {0};
unsigned long btnHidPulseEnd[NUM_LEDS] = {0};

// --- Estado de telemetría por canal B1..B11 ---
bool     telemActiva[NUM_LEDS]    = {false}; // true si este canal recibió datos
uint8_t  telemEstado[NUM_LEDS]    = {0};     // 0 o 1
uint8_t  canalLedMap[NUM_LEDS];              // índice físico (0..10) para B1..B11
uint8_t  canalColorIdx[NUM_LEDS];            // color 1..7 para B1..B11
unsigned long tUltimaTelem = 0;

// --- Buffer serie no bloqueante ---
char rxBuf[192];
uint8_t rxLen = 0;
bool ledsDirty = true;
unsigned long tUltimoSerie = 0;

uint32_t getColorById(uint8_t id) {
  switch (id) {
    case 2:  return tira.Color(255, 0, 0);     // Rojo
    case 3:  return tira.Color(0, 80, 255);    // Azul
    case 4:  return tira.Color(255, 200, 0);   // Amarillo
    case 5:  return tira.Color(0, 220, 255);   // Cian
    case 6:  return tira.Color(220, 220, 220); // Blanco
    case 7:  return tira.Color(255, 90, 0);    // Naranja
    case 1:
    default: return tira.Color(0, 220, 0);     // Verde
  }
}

void refrescarLeds() {
  uint32_t ledColors[NUM_LEDS];
  for (int i = 0; i < NUM_LEDS; i++) ledColors[i] = 0;

  bool hayLinkTelem = (tUltimaTelem > 0) && ((millis() - tUltimaTelem) < 4000UL);

  if (hayLinkTelem) {
    bool ledClaimed[NUM_LEDS] = {false};
    for (int ch = 0; ch < NUM_LEDS; ch++) {
      uint8_t phys = canalLedMap[ch];
      if (phys >= NUM_LEDS || !telemActiva[ch]) continue;
      ledClaimed[phys] = true;
      if (telemEstado[ch] > 0) {
        ledColors[phys] = getColorById(canalColorIdx[ch]);
      }
    }
    // LEDs aún no asignados en Multi-Arduino siguen mostrando su botón físico en rojo tenue
    for (int i = 0; i < NUM_LEDS; i++) {
      if (!ledClaimed[i] && estadoEstable[i] == LOW) {
        ledColors[i] = tira.Color(120, 0, 0);
      }
    }
  } else {
    // Sin conexión activa con la app: modo test local por botón
    for (int i = 0; i < NUM_LEDS; i++) {
      if (estadoEstable[i] == LOW) {
        ledColors[i] = tira.Color(255, 0, 0);
      }
    }
  }

  for (int i = 0; i < NUM_LEDS; i++) {
    tira.setPixelColor(i, ledColors[i]);
  }
  tira.show();
  ledsDirty = false;
}

void aplicarConfigCanal(const char* key, const char* val) {
  if (key[0] != 'B') return;
  int ch = atoi(key + 1) - 1;
  if (ch < 0 || ch >= NUM_LEDS) return;

  // Formatos aceptados:
  //   "8"        -> pin=8, led=ch+1, color=sin cambio
  //   "8,3"      -> pin=8, led=3
  //   "8,3,2"    -> pin=8, led=3, color=2
  char tmp[32];
  strncpy(tmp, val, sizeof(tmp) - 1);
  tmp[sizeof(tmp) - 1] = '\0';

  char* p1 = strtok(tmp, ",");
  char* p2 = strtok(nullptr, ",");
  char* p3 = strtok(nullptr, ",");

  if (p1) {
    int newPin = atoi(p1);
    if (newPin > 0 && newPin != pinWs2812 && newPin <= 21) {
      pinWs2812 = newPin;
      tira.setPin(pinWs2812);
      tira.begin();
      ledsDirty = true;
    }
  }
  if (p2) {
    int ledNum = atoi(p2);
    if (ledNum >= 1 && ledNum <= NUM_LEDS) {
      canalLedMap[ch] = (uint8_t)(ledNum - 1);
      ledsDirty = true;
    }
  } else {
    canalLedMap[ch] = (uint8_t)ch;
  }
  if (p3) {
    int col = atoi(p3);
    if (col >= 1 && col <= 7) {
      canalColorIdx[ch] = (uint8_t)col;
      ledsDirty = true;
    }
  }
  telemActiva[ch] = true;
}

void enviarEstadoBotones() {
  if (!Serial || Serial.availableForWrite() < 48) return;
  for (int i = 0; i < NUM_LEDS; i++) {
    Serial.print("BTN:");
    Serial.print(i + 1);
    Serial.print(":");
    Serial.println(estadoEstable[i] == LOW ? 1 : 0);
  }
}

void procesarLineaSerial(char* line) {
  if (strcmp(line, "QBTN") == 0) {
    enviarEstadoBotones();
    return;
  }
  if (strncmp(line, "BMODE:", 6) == 0) {
    for (int i = 0; i < NUM_LEDS; i++) btnHidMode[i] = 0;
    char* savePtr = nullptr;
    char* pair = strtok_r(line + 6, ";", &savePtr);
    bool changed = false;
    while (pair != nullptr) {
      char* eq = strchr(pair, '=');
      if (eq) {
        *eq = '\0';
        int idx = atoi(pair) - 1;
        int m = atoi(eq + 1);
        if (idx >= 0 && idx < NUM_LEDS && m >= 0 && m <= 2) {
          btnHidMode[idx] = (uint8_t)m;
          if (m != 0) {
            btnHidPulseEnd[idx] = 0;
            Joystick.setButton(idx, 0);
            changed = true;
          }
        }
      }
      pair = strtok_r(nullptr, ";", &savePtr);
    }
    if (changed) Joystick.sendState();
    return;
  }
  if (strncmp(line, "HPULSE:", 7) == 0) {
    int idx = atoi(line + 7) - 1;
    if (idx >= 0 && idx < NUM_LEDS) {
      Joystick.setButton(idx, 1);
      btnHidPulseEnd[idx] = millis() + 70UL;
      Joystick.sendState();
    }
    return;
  }
  if (strncmp(line, "CFG:", 4) == 0) {
    char* p = line + 4;
    char* savePtr = nullptr;
    char* pair = strtok_r(p, ";", &savePtr);
    while (pair != nullptr) {
      char* eq = strchr(pair, '=');
      if (eq) {
        *eq = '\0';
        aplicarConfigCanal(pair, eq + 1);
      }
      pair = strtok_r(nullptr, ";", &savePtr);
    }
    tUltimaTelem = millis();
    ledsDirty = true;
    enviarEstadoBotones();
    return;
  }

  // Formato KV: "B1=1;B2=0;..."
  bool parsedAny = false;
  char* savePtr = nullptr;
  char* pair = strtok_r(line, ";", &savePtr);
  while (pair != nullptr) {
    char* eq = strchr(pair, '=');
    if (eq && pair[0] == 'B') {
      int ch = atoi(pair + 1) - 1;
      int v  = atoi(eq + 1);
      if (ch >= 0 && ch < NUM_LEDS) {
        uint8_t nv = (v > 0) ? 1 : 0;
        if (!telemActiva[ch] || telemEstado[ch] != nv) {
          telemActiva[ch] = true;
          telemEstado[ch] = nv;
          ledsDirty = true;
        }
        parsedAny = true;
      }
    } else if (eq && strcmp(pair, "L1") == 0) {
      int cnt = constrain(atoi(eq + 1), 0, NUM_LEDS);
      for (int i = 0; i < NUM_LEDS; i++) {
        uint8_t nv = (i < cnt) ? 1 : 0;
        if (!telemActiva[i] || telemEstado[i] != nv) {
          telemActiva[i] = true;
          telemEstado[i] = nv;
          ledsDirty = true;
        }
      }
      parsedAny = true;
    }
    pair = strtok_r(nullptr, ";", &savePtr);
  }
  if (parsedAny) {
    tUltimaTelem = millis();
  }
}

void leerSerialNoBloqueante() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (rxLen > 0) {
        rxBuf[rxLen] = '\0';
        procesarLineaSerial(rxBuf);
        rxLen = 0;
      }
    } else if (rxLen < sizeof(rxBuf) - 1) {
      rxBuf[rxLen++] = c;
    }
  }
}

void enviarTelemetria() {
  Serial.print("DATA:0,0,0,0,");
  for (int i = 0; i < NUM_LEDS; i++) {
    Serial.print(estadoEstable[i] == LOW ? 1 : 0);
    if (i < NUM_LEDS - 1) Serial.print(",");
  }
  Serial.println(",125,125,125,125,125,125");
}

void setup() {
  Serial.begin(115200);

  for (int i = 0; i < NUM_LEDS; i++) {
    canalLedMap[i] = (uint8_t)i;
    canalColorIdx[i] = 1; // Verde por defecto
  }

  tira.begin();
  tira.setBrightness(170);
  tira.clear();
  tira.show();

  Joystick.begin(false);
  delay(300);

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

void loop() {
  unsigned long ahora = millis();
  bool huboCambio = false;

  leerSerialNoBloqueante();

  for (int i = 0; i < NUM_LEDS; i++) {
    if (btnHidPulseEnd[i] > 0 && ahora >= btnHidPulseEnd[i]) {
      Joystick.setButton(i, 0);
      btnHidPulseEnd[i] = 0;
      huboCambio = true;
    }

    int lectura = digitalRead(pinesBotones[i]);

    if (lectura != ultimaLectura[i]) {
      ultimaLectura[i] = lectura;
      tCambio[i] = ahora;
    }

    if ((ahora - tCambio[i]) >= REBOTE_MS && lectura != estadoEstable[i]) {
      estadoEstable[i] = lectura;
      if (btnHidMode[i] == 0) {
        Joystick.setButton(i, lectura == LOW ? 1 : 0);
        huboCambio = true;
      } else if (btnHidMode[i] == 1) {
        Joystick.setButton(i, 1);
        btnHidPulseEnd[i] = ahora + 70UL;
        huboCambio = true;
      }
      ledsDirty = true;
      if (Serial && Serial.availableForWrite() >= 24) {
        Serial.print("BTN:");
        Serial.print(i + 1);
        Serial.print(":");
        Serial.println(lectura == LOW ? 1 : 0);
      }
    }
  }

  if (huboCambio) {
    Joystick.sendState();
  }

  if (ledsDirty) {
    refrescarLeds();
  }

  if (ahora - tUltimoSerie >= 25 && Serial && Serial.availableForWrite() >= 64) {
    tUltimoSerie = ahora;
    enviarTelemetria();
  }
}

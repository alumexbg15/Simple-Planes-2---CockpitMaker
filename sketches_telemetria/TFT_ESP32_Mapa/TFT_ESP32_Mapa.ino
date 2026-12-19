// TFT_ESP32_Mapa.ino – Sistema Multi-Pantalla SimplePlanes 2 para ESP32 / ESP32-S3 + GC9A01 1.28" (240x240)
// Detecta automáticamente ESP32-S3 SuperMini vs ESP32-WROOM-32D (mismo cableado que FR-SGP Android):
//   ESP32-S3 SuperMini (FSPI): SCK=12, MOSI=11, CS=10, DC=9,  RST=8,  BLK=7
//   ESP32-WROOM-32D    (VSPI): SCK=18, MOSI=23, CS=5,  DC=16, RST=17, BLK=4
// Pantallas (botón BOOT GPIO 0):
//   - 1 clic corto: cambiar Pantalla (1: Mapa Real  ->  2: Horizonte PFD  ->  3: Radar Air/Ground)
//   - Doble clic (<350 ms): cambiar Zoom (15 / 30 / 60 / 120 m/px)
//   - Pulsación larga (>600 ms): alternar Heading-Up / North-Up

#include <Arduino.h>
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_GC9A01A.h>
#include <Adafruit_NeoPixel.h>
#include <math.h>
#include "map_data.h"
#if __has_include("aux_io_config.h")
  #include "aux_io_config.h"
#endif

#if defined(CONFIG_IDF_TARGET_ESP32S3) && defined(ARDUINO_USB_MODE) && (ARDUINO_USB_MODE == 0)
  #include "USB.h"
  #include "USBHIDGamepad.h"
  #define ESP32_USE_TINYUSB_HID 1
  static USBHIDGamepad g_gamepad;
  #if !ARDUINO_USB_CDC_ON_BOOT
    static USBCDC g_usbSerial;
    #define HOST_SERIAL g_usbSerial
  #else
    #define HOST_SERIAL Serial
  #endif
#else
  #define ESP32_USE_TINYUSB_HID 0
  #define HOST_SERIAL Serial
#endif

#ifndef AUX_DEFAULT_S1_PIN
  #define AUX_DEFAULT_S1_PIN -1
#endif
#ifndef AUX_DEFAULT_S2_PIN
  #define AUX_DEFAULT_S2_PIN -1
#endif
#ifndef AUX_DEFAULT_S3_PIN
  #define AUX_DEFAULT_S3_PIN -1
#endif
#ifndef AUX_DEFAULT_S4_PIN
  #define AUX_DEFAULT_S4_PIN -1
#endif
#ifndef AUX_DEFAULT_M1_PIN
  #define AUX_DEFAULT_M1_PIN -1
#endif
#ifndef AUX_DEFAULT_M_ENA_ARR
  #define AUX_DEFAULT_M_ENA_ARR AUX_DEFAULT_M1_PIN, -1, -1, -1
#endif
#ifndef AUX_DEFAULT_M_IN1_ARR
  #define AUX_DEFAULT_M_IN1_ARR -1, -1, -1, -1
#endif
#ifndef AUX_DEFAULT_M_IN2_ARR
  #define AUX_DEFAULT_M_IN2_ARR -1, -1, -1, -1
#endif
#ifndef AUX_DEFAULT_WS_PIN
  #define AUX_DEFAULT_WS_PIN -1
#endif
#ifndef AUX_EXTRA_BTN_COUNT
  #define AUX_EXTRA_BTN_COUNT 0
  #define AUX_EXTRA_BTN_PINS -1
#endif

#if defined(CONFIG_IDF_TARGET_ESP32S3)
  #define TFT_SCK   12
  #define TFT_MOSI  11
  #define TFT_CS    10
  #define TFT_DC     9
  #define TFT_RST    8
  #define TFT_BLK    7
  #define TFT_SPI_HOST FSPI
  // Pantalla 2 en bus SPI independiente (HSPI): no requiere pin CS (compatible con TFT 7 pines con R8 pull-down)
  #define TFT2_SCK_DEFAULT   5
  #define TFT2_MOSI_DEFAULT  6
  #define TFT2_CS_DEFAULT   -1
  #define TFT2_SPI_HOST     HSPI
#else
  #define TFT_SCK   18
  #define TFT_MOSI  23
  #define TFT_CS     5
  #define TFT_DC    16
  #define TFT_RST   17
  #define TFT_BLK    4
  #define TFT_SPI_HOST VSPI
  #define TFT2_SCK_DEFAULT  -1
  #define TFT2_MOSI_DEFAULT -1
  #define TFT2_CS_DEFAULT   -1
#endif
#define BTN_MODE   0

#define SCR_W   240
#define SCR_H   240
#define BAND_H  48     // 5 bandas x 48 px = 23.040 bytes RAM (seguro en cualquier ESP32)
#define CX      120
#define CY      120

SPIClass tftSPI(TFT_SPI_HOST);
#if defined(CONFIG_IDF_TARGET_ESP32S3)
SPIClass tftSPI2(TFT2_SPI_HOST);
#endif
Adafruit_GC9A01A tft1(&tftSPI, TFT_DC, TFT_CS, TFT_RST);
Adafruit_GC9A01A* tft2 = nullptr;
Adafruit_GC9A01A* g_activeTft = &tft1;
#define tft (*g_activeTft)
int g_tft2SckPin = TFT2_SCK_DEFAULT;
int g_tft2MosiPin = TFT2_MOSI_DEFAULT;
int g_tft2CsPin = TFT2_CS_DEFAULT;
bool g_tft2Enabled = false;
int g_screenMode2 = 1; // SCR_PFD (Giroscopio) por defecto en Pantalla 2
int g_lastHostMode2 = -1;
GFXcanvas16* g_band = nullptr;

// Colores RGB565
static const uint16_t COL_BG       = 0x0000;
static const uint16_t COL_OCEAN    = 0x016B;
static const uint16_t COL_GRID     = 0x1328;
static const uint16_t COL_RING     = 0x2589;
static const uint16_t COL_RADAR_BG = 0x00C2;
static const uint16_t COL_RADAR_LN = 0x03E0;
static const uint16_t COL_AG_BG    = 0x1080;
static const uint16_t COL_AG_LN    = 0x6280;
static const uint16_t COL_SKY      = 0x1B9B;
static const uint16_t COL_GROUND   = 0x6202;
static const uint16_t COL_TEXT     = 0xFFFF;
static const uint16_t COL_CYAN     = 0x07FF;
static const uint16_t COL_YELLOW   = 0xFFE0;
static const uint16_t COL_GREEN    = 0x07E0;
static const uint16_t COL_ORANGE   = 0xFD20;
static const uint16_t COL_RED      = 0xF800;
static const uint16_t COL_MAGENTA  = 0xF81F;
static const uint16_t COL_TRAIL    = 0x06FF;

struct NavState {
  float gx;
  float gz;
  float heading;
  float speedKmh;
  float altMsl;
  float altAgl;
  float pitch;
  float roll;
  float mach;
  int throttlePct;
  int fuelPct;
  bool gearDown;
  int warnState; // 0=None, 1=Acq, 2=Locked
  bool valid;
  unsigned long lastRxMs;
};

NavState g_nav = {
  SP2_WORLD_ORIGIN_X + SP2_WORLD_SIZE_X * 0.5f,
  SP2_WORLD_ORIGIN_Z + SP2_WORLD_SIZE_Z * 0.5f,
  0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
  0, 100, true, 0, false, 0
};

#define MAX_CONTACTS 16
struct Contact {
  char kind; // 'P'=Player Air, 'Q'=Player Ground, 'A'=Air AI, 'G'=Ground AI
  float x;
  float z;
  float hdg;
};
Contact g_contacts[MAX_CONTACTS];
int g_contactCount = 0;

// Estela del avión persistente durante todo el vuelo hasta reset
#define TRAIL_MAX 1024
float g_trailX[TRAIL_MAX];
float g_trailZ[TRAIL_MAX];
int g_trailCount = 0;
float g_lastTrailX = 1e9f;
float g_lastTrailZ = 1e9f;
float g_prevGx = 0.0f;
float g_prevGz = 0.0f;
bool  g_hasPrevPos = false;

// Modos y controles (controlables en vivo desde Multi Controlador y con botón BOOT)
enum ScreenMode { SCR_MAP = 0, SCR_PFD = 1, SCR_RADAR = 2, SCR_GAUGE = 3, SCR_RUNWAY = 4, SCR_RADAR_AG = 5, SCR_CAM = 6 };
enum RadarFilter { RF_ALL = 0, RF_AA = 1, RF_AG = 2 };
int g_screenMode = SCR_MAP;
int g_radarFilter = RF_ALL;
int g_lastHostMode = -1;
const float ZOOM_LEVELS[] = {15.0f, 30.0f, 60.0f, 120.0f};
int g_zoomIdx = 1;
float g_customZoomMpp = 0.0f;
bool g_headingUp = true;
int g_rwyManualIdx = -1; // -1 = pista más cercana automática; >=0 = pista manual

// Estado de cámara de otro jugador (SCR_CAM) - miniatura nativa 1:1 112x84 en escala de grises (8-bit)
#define CAM_W 112
#define CAM_H 84
#define CAM_FRAME_BYTES (CAM_W * CAM_H)
#define CAM_X0 ((SCR_W - CAM_W) / 2)
#define CAM_Y0 76
struct CamState {
  int plyIdx;
  int plyTotal;
  int pov;
  int spdKmh;
  int altM;
  int hdg;
  float pitch;
  float roll;
  int distM;
  float gx;
  float gz;
  bool isPfdOnly;
  bool isMapOnly;
  bool hasFrame;
  unsigned long lastRxMs;
  char name[24];
};
CamState g_cam = {0, 1, 0, 0, 0, 0, 0.0f, 0.0f, 0, 0.0f, 0.0f, false, false, false, 0, "JUGADOR"};
uint8_t* g_camBuf = nullptr;
uint8_t* g_camRxBuf = nullptr;
static uint16_t g_gray565[256];
int g_camRxRemaining = 0;
int g_camRxOffset = 0;
unsigned long g_camRxStartMs = 0;
int g_lastFullScreenMode = -1;
int g_lastCamSubMode = -1;
unsigned long g_lastCamChromeMs = 0;

// Estado del modo Reloj / Indicador Circular (SCR_GAUGE)
float g_gaugeVal = 0.0f;
float g_gaugeMin = 0.0f;
float g_gaugeMax = 100.0f;
char  g_gaugeTitle[28] = "TELEMETRIA";

// Botón BOOT (1 clic=pantalla, doble clic=zoom/pista, largo=Heading-Up o AUTO pista)
bool g_btnLast = HIGH;
unsigned long g_btnDownMs = 0;
unsigned long g_lastClickUpMs = 0;
bool g_pendingSingleClick = false;
bool g_btnLongHandled = false;

static void clearTrail() {
  g_trailCount = 0;
  g_lastTrailX = 1e9f;
  g_lastTrailZ = 1e9f;
}

static void addTrailPoint(float x, float z) {
  float dx = x - g_lastTrailX;
  float dz = z - g_lastTrailZ;
  if (g_trailCount > 0 && (dx * dx + dz * dz) < (70.0f * 70.0f)) return;
  if (g_trailCount >= TRAIL_MAX) {
    // Compactar conservando 1 de cada 2 puntos para no borrar el inicio del vuelo
    int half = TRAIL_MAX / 2;
    for (int i = 0; i < half; i++) {
      g_trailX[i] = g_trailX[i * 2];
      g_trailZ[i] = g_trailZ[i * 2];
    }
    g_trailCount = half;
  }
  g_lastTrailX = x;
  g_lastTrailZ = z;
  g_trailX[g_trailCount] = x;
  g_trailZ[g_trailCount] = z;
  g_trailCount++;
}

static int countRunways() {
  int n = 0;
  for (int i = 0; i < SP2_POI_COUNT; i++) {
    if (SP2_POIS[i].runway) n++;
  }
  return n;
}

static void stepRunwaySelection(int delta) {
  int total = countRunways();
  if (total <= 0) {
    g_rwyManualIdx = -1;
    return;
  }
  if (g_rwyManualIdx < 0) {
    g_rwyManualIdx = (delta >= 0) ? 0 : (total - 1);
  } else {
    g_rwyManualIdx += delta;
    if (g_rwyManualIdx < 0 || g_rwyManualIdx >= total) {
      g_rwyManualIdx = -1; // vuelve a AUTO (más cercana)
    }
  }
}

static bool parseNavLine(char* line) {
  if (strncmp(line, "NAV:", 4) != 0) return false;
  char* p = line + 4;
  float vals[13];
  int count = 0;
  char* savePtr = nullptr;
  char* tok = strtok_r(p, ",", &savePtr);
  while (tok != nullptr && count < 13) {
    vals[count++] = atof(tok);
    tok = strtok_r(nullptr, ",", &savePtr);
  }
  if (count < 6) return false;

  // Si el avión reaparece lejos de golpe (>800 m entre ticks) o vuelve tras >5 s sin señal, reiniciar rastro
  if (g_hasPrevPos) {
    float jump = hypotf(vals[0] - g_prevGx, vals[1] - g_prevGz);
    if (jump > 800.0f) clearTrail();
  }
  g_prevGx = vals[0];
  g_prevGz = vals[1];
  g_hasPrevPos = true;

  g_nav.gx = vals[0];
  g_nav.gz = vals[1];
  g_nav.heading = vals[2];
  g_nav.speedKmh = vals[3];
  g_nav.altMsl = vals[4];
  g_nav.altAgl = vals[5];
  if (count >= 13) {
    g_nav.pitch = vals[6];
    g_nav.roll = vals[7];
    g_nav.mach = vals[8];
    g_nav.throttlePct = (int)vals[9];
    g_nav.fuelPct = (int)vals[10];
    g_nav.gearDown = vals[11] >= 0.5f;
    g_nav.warnState = (int)vals[12];
  }
  g_nav.valid = true;
  g_nav.lastRxMs = millis();
  addTrailPoint(g_nav.gx, g_nav.gz);
  return true;
}

static bool parseContactsLine(char* line) {
  if (strncmp(line, "TGTS:", 5) != 0) return false;
  char* p = line + 5;
  g_contactCount = 0;
  if (strncmp(p, "NONE", 4) == 0 || *p == '\0') return true;

  char* saveOuter = nullptr;
  char* entry = strtok_r(p, ";", &saveOuter);
  while (entry != nullptr && g_contactCount < MAX_CONTACTS) {
    char* saveInner = nullptr;
    char* tag = strtok_r(entry, ",", &saveInner);
    char* sx  = strtok_r(nullptr, ",", &saveInner);
    char* sz  = strtok_r(nullptr, ",", &saveInner);
    char* sh  = strtok_r(nullptr, ",", &saveInner);
    if (tag && sx && sz && sh) {
      char k = 'G';
      if (tag[0] == 'P') k = (tag[1] == 'G') ? 'Q' : 'P';
      else if (tag[0] == 'A') k = 'A';
      g_contacts[g_contactCount].kind = k;
      g_contacts[g_contactCount].x = atof(sx);
      g_contacts[g_contactCount].z = atof(sz);
      g_contacts[g_contactCount].hdg = atof(sh);
      g_contactCount++;
    }
    entry = strtok_r(nullptr, ";", &saveOuter);
  }
  return true;
}

// ============================================================================
// Salidas y Entradas Auxiliares en el mismo ESP32 / ESP32-S3 de la pantalla:
//   - S1, S2 : Servos estándar 50 Hz (500..2400 us) por hardware LEDC (0 jitter)
//   - M1     : Motor / Ventilador PWM (0..255 a 5 kHz)
//   - B1..B8 : LEDs digitales ON/OFF
//   - Botones extra opcionales -> envían "BTN:<n>\n" por USB Serial
// ============================================================================
#define SERVO_FREQ_HZ   50
#define SERVO_RES_BITS  13  // 0..8191 (periodo 20.000 us -> ~778 pasos entre 500 y 2400 us)

static int g_pinS[4] = {
  AUX_DEFAULT_S1_PIN, AUX_DEFAULT_S2_PIN, AUX_DEFAULT_S3_PIN, AUX_DEFAULT_S4_PIN
};
static int g_angS[4] = {-1, -1, -1, -1};
static int g_pinMEna[4] = { AUX_DEFAULT_M_ENA_ARR };
static int g_pinMIn1[4] = { AUX_DEFAULT_M_IN1_ARR };
static int g_pinMIn2[4] = { AUX_DEFAULT_M_IN2_ARR };
static int g_pwmM[4]    = {-1, -1, -1, -1};

// LEDs digitales y tira WS2812 (B1..B16 + L1)
#define AUX_MAX_WS_LEDS 30
#define AUX_MAX_B_CH    16
static bool g_wsEnabled = false;
static int  g_pinWs = -1;
static Adafruit_NeoPixel g_strip(AUX_MAX_WS_LEDS, 1, NEO_GRB + NEO_KHZ800);
static int  g_wsBarCount = -1;
static uint8_t g_bModo[AUX_MAX_B_CH]  = {0}; // 0=off, 1=digital, 2=ws2812
static int     g_pinB[AUX_MAX_B_CH]   = {-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1};
static uint8_t g_bWsIdx[AUX_MAX_B_CH] = {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15};
static uint8_t g_bWsCol[AUX_MAX_B_CH] = {1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1};
static uint8_t g_bVal[AUX_MAX_B_CH]   = {0};
static bool    g_wsDirty = false;
static int8_t  g_btnLedIdx[AUX_MAX_WS_LEDS];
static uint8_t g_btnLedCol[AUX_MAX_WS_LEDS];
static uint8_t g_btnLedInv[AUX_MAX_WS_LEDS];
static uint8_t g_btnHidMode[AUX_MAX_WS_LEDS];
static unsigned long g_btnHidPulseEnd[AUX_MAX_WS_LEDS];
static uint32_t g_hidBtnMask = 0;
static uint32_t g_hidBtnSent = 0xFFFFFFFFUL;

static void syncEspGamepad(bool force = false) {
#if ESP32_USE_TINYUSB_HID
  if (!(bool)USB) return;
  if (force || g_hidBtnMask != g_hidBtnSent) {
    if (g_gamepad.send(0, 0, 0, 0, 0, 0, HAT_CENTER, g_hidBtnMask)) {
      g_hidBtnSent = g_hidBtnMask;
    }
  }
#else
  (void)force;
#endif
}

static const int g_auxBtnPins[] = { AUX_EXTRA_BTN_PINS };
static bool g_auxBtnLast[AUX_EXTRA_BTN_COUNT > 0 ? AUX_EXTRA_BTN_COUNT : 1];
static unsigned long g_auxBtnMs[AUX_EXTRA_BTN_COUNT > 0 ? AUX_EXTRA_BTN_COUNT : 1];

static void reclaimSpiAndCsPins() {
  tftSPI.begin(TFT_SCK, -1, TFT_MOSI, -1);
  pinMode(TFT_CS, OUTPUT);
  digitalWrite(TFT_CS, HIGH);
  if (g_tft2CsPin > 0) {
    pinMode(g_tft2CsPin, OUTPUT);
    digitalWrite(g_tft2CsPin, HIGH);
  }
}

static bool ensureTft2(int sck2, int mosi2, int cs2) {
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  bool separateBus = (sck2 > 0 && mosi2 > 0 && (sck2 != TFT_SCK || mosi2 != TFT_MOSI));
  if (!separateBus) {
    if (cs2 <= 0 || cs2 == TFT_CS || cs2 == TFT_SCK || cs2 == TFT_MOSI || cs2 == TFT_DC || cs2 == TFT_RST || cs2 == TFT_BLK) {
      return false;
    }
  }
  if (tft2 == nullptr || sck2 != g_tft2SckPin || mosi2 != g_tft2MosiPin || cs2 != g_tft2CsPin) {
    if (tft2 != nullptr) {
      delete tft2;
      tft2 = nullptr;
    }
    g_tft2SckPin = sck2;
    g_tft2MosiPin = mosi2;
    g_tft2CsPin = cs2;
    reclaimSpiAndCsPins();
    if (separateBus) {
      tftSPI2.end();
      tftSPI2.begin(g_tft2SckPin, -1, g_tft2MosiPin, -1);
      // RST = -1 para no resetear TFT 1; CS puede ser -1 (pull-down R8) o un GPIO válido
      tft2 = new Adafruit_GC9A01A(&tftSPI2, TFT_DC, (g_tft2CsPin > 0) ? g_tft2CsPin : -1, -1);
      tft2->begin(40000000);
      tftSPI2.begin(g_tft2SckPin, -1, g_tft2MosiPin, -1);
    } else {
      tft2 = new Adafruit_GC9A01A(&tftSPI, TFT_DC, g_tft2CsPin, -1);
      tft2->begin(40000000);
    }
    reclaimSpiAndCsPins();
    tft2->setRotation(0);
    tft2->fillScreen(COL_BG);
    if (g_tft2CsPin > 0) digitalWrite(g_tft2CsPin, HIGH);
  }
  g_tft2Enabled = true;
  return true;
#else
  (void)sck2; (void)mosi2; (void)cs2;
  return false;
#endif
}

static bool isPinSafeForAux(int p) {
  if (p <= 0) return false;
  if (p == TFT_SCK || p == TFT_MOSI || p == TFT_CS || p == TFT_DC || p == TFT_RST || p == TFT_BLK || p == BTN_MODE) {
    return false;
  }
  if (p == g_tft2SckPin || p == g_tft2MosiPin || (g_tft2CsPin > 0 && p == g_tft2CsPin)) {
    return false;
  }
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  if (p == 19 || p == 20) return false;          // USB nativo D-/D+
  if (p >= 26 && p <= 37) return false;          // Flash / PSRAM interna
  if (p > 48) return false;
#else
  if (p >= 6 && p <= 11) return false;           // Flash SPI interna WROOM-32D
  if (p >= 34) return false;                     // Pines solo entrada (34..39) no sirven para PWM/Servo
#endif
  return true;
}

static uint32_t angleToServoDuty(int angleDeg) {
  int ang = constrain(angleDeg, 0, 180);
  uint32_t pulseUs = 500UL + ((uint32_t)ang * 1900UL) / 180UL;
  return (pulseUs * ((1UL << SERVO_RES_BITS))) / 20000UL;
}

static void attachServoEsp32(int slot, int newPin) {
  int idx = slot - 1;
  if (idx < 0 || idx >= 4 || !isPinSafeForAux(newPin)) return;
  if (g_pinS[idx] == newPin && g_angS[idx] >= 0) return;
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  if (g_pinS[idx] >= 0 && g_pinS[idx] != newPin) ledcDetach(g_pinS[idx]);
  ledcAttach(newPin, SERVO_FREQ_HZ, SERVO_RES_BITS);
  g_pinS[idx] = newPin;
  ledcWrite(g_pinS[idx], angleToServoDuty(90));
#else
  if (g_pinS[idx] >= 0 && g_pinS[idx] != newPin) ledcDetachPin(g_pinS[idx]);
  ledcSetup(idx, SERVO_FREQ_HZ, SERVO_RES_BITS);
  ledcAttachPin(newPin, idx);
  g_pinS[idx] = newPin;
  ledcWrite(idx, angleToServoDuty(90));
#endif
  g_angS[idx] = 90;
}

static void writeServoEsp32(int slot, int angleDeg) {
  int idx = slot - 1;
  if (idx < 0 || idx >= 4 || g_pinS[idx] < 0) return;
  int ang = constrain(angleDeg, 0, 180);
  if (ang == g_angS[idx]) return;
  g_angS[idx] = ang;
  uint32_t duty = angleToServoDuty(ang);
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  ledcWrite(g_pinS[idx], duty);
#else
  ledcWrite(idx, duty);
#endif
}

static void attachMotorEsp32(int idx, int ena, int in1, int in2) {
  if (idx < 0 || idx >= 4) return;
  if (!isPinSafeForAux(ena)) return;
  if (in1 >= 0 && isPinSafeForAux(in1)) {
    g_pinMIn1[idx] = in1;
    pinMode(in1, OUTPUT);
    digitalWrite(in1, LOW);
  } else {
    g_pinMIn1[idx] = -1;
  }
  if (in2 >= 0 && isPinSafeForAux(in2)) {
    g_pinMIn2[idx] = in2;
    pinMode(in2, OUTPUT);
    digitalWrite(in2, LOW);
  } else {
    g_pinMIn2[idx] = -1;
  }
  if (g_pinMEna[idx] == ena && g_pwmM[idx] >= 0) return;
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  if (g_pinMEna[idx] >= 0 && g_pinMEna[idx] != ena) ledcDetach(g_pinMEna[idx]);
  ledcAttach(ena, 5000, 8);
  g_pinMEna[idx] = ena;
  ledcWrite(g_pinMEna[idx], 0);
#else
  if (g_pinMEna[idx] >= 0 && g_pinMEna[idx] != ena) ledcDetachPin(g_pinMEna[idx]);
  ledcSetup(4 + idx, 5000, 8);
  ledcAttachPin(ena, 4 + idx);
  g_pinMEna[idx] = ena;
  ledcWrite(4 + idx, 0);
#endif
  g_pwmM[idx] = 0;
}

static void writeMotorEsp32(int idx, int pwmVal) {
  if (idx < 0 || idx >= 4) return;
  int ena = g_pinMEna[idx];
  if (ena < 0) return;
  int p = constrain(pwmVal, 0, 255);
  if (p == g_pwmM[idx]) return;
  g_pwmM[idx] = p;
  int in1 = g_pinMIn1[idx];
  int in2 = g_pinMIn2[idx];
  if (p <= 0) {
    if (in1 >= 0) digitalWrite(in1, LOW);
    if (in2 >= 0) digitalWrite(in2, LOW);
  } else {
    if (in1 >= 0) digitalWrite(in1, HIGH);
    if (in2 >= 0) digitalWrite(in2, LOW);
  }
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  ledcWrite(ena, (uint32_t)p);
#else
  ledcWrite(4 + idx, (uint32_t)p);
#endif
}

static uint32_t auxWsColor(uint8_t id) {
  switch (id) {
    case 2:  return g_strip.Color(255, 0, 0);
    case 3:  return g_strip.Color(0, 80, 255);
    case 4:  return g_strip.Color(255, 200, 0);
    case 5:  return g_strip.Color(0, 220, 255);
    case 6:  return g_strip.Color(220, 220, 220);
    case 7:  return g_strip.Color(255, 90, 0);
    case 1:
    default: return g_strip.Color(0, 220, 0);
  }
}

static void ensureEspWsPin(int p) {
  if (!isPinSafeForAux(p)) return;
  for (int i = 0; i < 4; i++) {
    if (g_pinS[i] == p) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
      ledcDetach(p);
#else
      ledcDetachPin(p);
#endif
      g_pinS[i] = -1;
      g_angS[i] = -1;
    }
  }
  for (int i = 0; i < 4; i++) {
    if (g_pinMEna[i] == p) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
      ledcDetach(p);
#else
      ledcDetachPin(p);
#endif
      g_pinMEna[i] = -1;
      g_pwmM[i] = -1;
    }
  }
  if (!g_wsEnabled || p != g_pinWs) {
    g_pinWs = p;
    g_wsEnabled = true;
    g_strip.setPin(g_pinWs);
    g_strip.begin();
    g_strip.setBrightness(170);
    g_wsDirty = true;
  }
}

static void refreshEspWs2812() {
  if (!g_wsEnabled || !g_wsDirty) return;
  uint32_t cols[AUX_MAX_WS_LEDS] = {0};
  bool claimed[AUX_MAX_WS_LEDS] = {false};

  if (g_wsBarCount >= 0) {
    for (int i = 0; i < g_wsBarCount && i < AUX_MAX_WS_LEDS; i++) {
      cols[i] = g_strip.Color(0, 180, 0);
    }
  }
  for (int ch = 0; ch < AUX_MAX_B_CH; ch++) {
    if (g_bModo[ch] == 2 && g_bWsIdx[ch] < AUX_MAX_WS_LEDS) {
      uint8_t phys = g_bWsIdx[ch];
      claimed[phys] = true;
      cols[phys] = (g_bVal[ch] > 0) ? auxWsColor(g_bWsCol[ch]) : 0;
    }
  }
  bool btnOwned[AUX_MAX_WS_LEDS] = {false};
  for (int i = 0; i < AUX_EXTRA_BTN_COUNT && i < AUX_MAX_WS_LEDS; i++) {
    int8_t ledIdx = g_btnLedIdx[i];
    if (ledIdx >= 0 && ledIdx < AUX_MAX_WS_LEDS && !claimed[ledIdx]) {
      if (!btnOwned[ledIdx]) {
        cols[ledIdx] = 0;
        btnOwned[ledIdx] = true;
      }
      bool active = g_btnLedInv[i] ? (g_auxBtnLast[i] == HIGH) : (g_auxBtnLast[i] == LOW);
      if (active) {
        cols[ledIdx] = auxWsColor(g_btnLedCol[i]);
      }
    }
  }
  for (int i = 0; i < AUX_MAX_WS_LEDS; i++) {
    g_strip.setPixelColor(i, cols[i]);
  }
  g_strip.show();
  g_wsDirty = false;
}

static bool parseScreenCmdLine(char* line) {
  // Comandos directos desde Variables (Multi Controlador)
  if (strncmp(line, "CMD:", 4) == 0) {
    const char* cmd = line + 4;
    if (strcmp(cmd, "SCR_NEXT") == 0) {
      g_screenMode = (g_screenMode + 1) % 7;
      g_lastHostMode = g_screenMode;
      return true;
    }
    if (strcmp(cmd, "SCR2_NEXT") == 0) {
      ensureTft2(g_tft2SckPin, g_tft2MosiPin, g_tft2CsPin);
      g_screenMode2 = (g_screenMode2 + 1) % 7;
      g_lastHostMode2 = g_screenMode2;
      return true;
    }
    if (strcmp(cmd, "RF_NEXT") == 0 || strcmp(cmd, "RF_TOGGLE") == 0) {
      if (g_screenMode == SCR_RADAR_AG) {
        g_screenMode = SCR_RADAR;
        g_radarFilter = RF_AA;
      } else if (g_screenMode == SCR_RADAR) {
        g_radarFilter = (g_radarFilter + 1) % 3;
      } else {
        g_screenMode = SCR_RADAR_AG;
        g_radarFilter = RF_AG;
      }
      g_lastHostMode = g_screenMode;
      return true;
    }
    if (strcmp(cmd, "RF_AA") == 0) {
      g_radarFilter = RF_AA;
      if (g_screenMode == SCR_RADAR_AG) {
        g_screenMode = SCR_RADAR;
        g_lastHostMode = SCR_RADAR;
      }
      return true;
    }
    if (strcmp(cmd, "RF_AG") == 0) {
      g_radarFilter = RF_AG;
      g_screenMode = SCR_RADAR_AG;
      g_lastHostMode = SCR_RADAR_AG;
      return true;
    }
    if (strcmp(cmd, "ZOOM_NEXT") == 0) {
      g_customZoomMpp = 0.0f;
      g_zoomIdx = (g_zoomIdx + 1) % (sizeof(ZOOM_LEVELS) / sizeof(ZOOM_LEVELS[0]));
      return true;
    }
    if (strcmp(cmd, "HDG_TOGGLE") == 0) {
      g_headingUp = !g_headingUp;
      return true;
    }
    if (strcmp(cmd, "TRAIL_CLEAR") == 0) {
      clearTrail();
      return true;
    }
    if (strcmp(cmd, "RWY_NEXT") == 0) {
      stepRunwaySelection(1);
      return true;
    }
    if (strcmp(cmd, "RWY_PREV") == 0) {
      stepRunwaySelection(-1);
      return true;
    }
    if (strcmp(cmd, "RWY_NEAREST") == 0) {
      g_rwyManualIdx = -1;
      return true;
    }
    return false;
  }

  // Formato: SCR2:<mode>,<zoomMpp_o_pista>,<northUp> (Pantalla TFT 2 independiente)
  if (strncmp(line, "SCR2:", 5) == 0) {
    ensureTft2(g_tft2SckPin, g_tft2MosiPin, g_tft2CsPin);
    char* savePtr = nullptr;
    char* sm = strtok_r(line + 5, ",", &savePtr);
    char* sz = strtok_r(nullptr, ",", &savePtr);
    char* sn = strtok_r(nullptr, ",", &savePtr);
    bool changed = false;
    int parsedMode = g_screenMode2;
    if (sm) {
      parsedMode = constrain(atoi(sm), 0, 6);
      if (parsedMode != g_lastHostMode2) {
        g_lastHostMode2 = parsedMode;
        g_screenMode2 = parsedMode;
        if (parsedMode == SCR_RADAR_AG) g_radarFilter = RF_AG;
        else if (parsedMode == SCR_RADAR && g_radarFilter == RF_AG) g_radarFilter = RF_ALL;
        changed = true;
      }
    }
    if (sz) {
      float z = atof(sz);
      if (parsedMode == SCR_RUNWAY) {
        int total = countRunways();
        int req = (int)roundf(z);
        int wantIdx = (req >= 1 && req <= total) ? (req - 1) : -1;
        if (wantIdx != g_rwyManualIdx) {
          g_rwyManualIdx = wantIdx;
          changed = true;
        }
      } else if (z >= 5.0f && z <= 500.0f) {
        if (fabsf(z - g_customZoomMpp) > 0.5f) {
          g_customZoomMpp = z;
          changed = true;
        }
      }
    }
    if (sn && parsedMode != SCR_RUNWAY) {
      bool wantHdgUp = (atoi(sn) == 0);
      if (wantHdgUp != g_headingUp) {
        g_headingUp = wantHdgUp;
        changed = true;
      }
    }
    return changed;
  }

  // Formato: SCR:<mode>,<zoomMpp_o_pista>,<northUp>
  if (strncmp(line, "SCR:", 4) == 0) {
    char* savePtr = nullptr;
    char* sm = strtok_r(line + 4, ",", &savePtr);
    char* sz = strtok_r(nullptr, ",", &savePtr);
    char* sn = strtok_r(nullptr, ",", &savePtr);
    bool changed = false;
    int parsedMode = g_screenMode;
    if (sm) {
      parsedMode = constrain(atoi(sm), 0, 6);
      if (parsedMode != g_lastHostMode) {
        g_lastHostMode = parsedMode;
        g_screenMode = parsedMode;
        if (parsedMode == SCR_RADAR_AG) g_radarFilter = RF_AG;
        else if (parsedMode == SCR_RADAR && g_radarFilter == RF_AG) g_radarFilter = RF_ALL;
        changed = true;
      }
    }
    if (sz) {
      float z = atof(sz);
      if (parsedMode == SCR_RUNWAY) {
        int total = countRunways();
        int req = (int)roundf(z);
        int wantIdx = (req >= 1 && req <= total) ? (req - 1) : -1;
        if (wantIdx != g_rwyManualIdx) {
          g_rwyManualIdx = wantIdx;
          changed = true;
        }
      } else {
        float newCustom = (z >= 5.0f && z <= 500.0f) ? z : 0.0f;
        if (fabsf(newCustom - g_customZoomMpp) > 0.5f) {
          g_customZoomMpp = newCustom;
          changed = true;
        }
      }
    }
    if (sn && parsedMode != SCR_RUNWAY) {
      bool wantHdgUp = (atoi(sn) == 0);
      if (wantHdgUp != g_headingUp) {
        g_headingUp = wantHdgUp;
        changed = true;
      }
    }
    return changed;
  }

  // Formato: GAUGE:<val>,<min>,<max>,<label>
  if (strncmp(line, "GAUGE:", 6) == 0) {
    char* savePtr = nullptr;
    char* sv   = strtok_r(line + 6, ",", &savePtr);
    char* smin = strtok_r(nullptr, ",", &savePtr);
    char* smax = strtok_r(nullptr, ",", &savePtr);
    char* slbl = strtok_r(nullptr, "", &savePtr);
    if (sv) g_gaugeVal = atof(sv);
    if (smin) g_gaugeMin = atof(smin);
    if (smax) g_gaugeMax = atof(smax);
    if (slbl && *slbl) {
      while (*slbl == ' ' || *slbl == ',') slbl++;
      strncpy(g_gaugeTitle, slbl, sizeof(g_gaugeTitle) - 1);
      g_gaugeTitle[sizeof(g_gaugeTitle) - 1] = '\0';
    }
    if (g_screenMode != SCR_GAUGE && g_screenMode2 != SCR_GAUGE) {
      g_lastHostMode = SCR_GAUGE;
      g_screenMode = SCR_GAUGE;
    }
    g_nav.valid = true;
    g_nav.lastRxMs = millis();
    return true;
  }
  return false;
}

static bool parseCamLine(char* line) {
  if (strncmp(line, "CAMG:", 5) == 0) {
    char* savePtr = nullptr;
    char* sw = strtok_r(line + 5, ",", &savePtr);
    char* sh = strtok_r(nullptr, ",", &savePtr);
    char* sply = strtok_r(nullptr, ",", &savePtr);
    char* stot = strtok_r(nullptr, ",", &savePtr);
    char* spov = strtok_r(nullptr, ",", &savePtr);
    char* sspd = strtok_r(nullptr, ",", &savePtr);
    char* salt = strtok_r(nullptr, ",", &savePtr);
    char* shdg = strtok_r(nullptr, ",", &savePtr);
    char* spit = strtok_r(nullptr, ",", &savePtr);
    char* srol = strtok_r(nullptr, ",", &savePtr);
    char* sdst = strtok_r(nullptr, ",", &savePtr);
    char* snam = strtok_r(nullptr, "", &savePtr);
    int w = sw ? atoi(sw) : 0;
    int h = sh ? atoi(sh) : 0;
    int prevPly = g_cam.plyIdx;
    int prevPov = g_cam.pov;
    if (sply) g_cam.plyIdx = atoi(sply);
    if (stot) g_cam.plyTotal = max(1, atoi(stot));
    if (spov) g_cam.pov = atoi(spov);
    if (sspd) g_cam.spdKmh = atoi(sspd);
    if (salt) g_cam.altM = atoi(salt);
    if (shdg) g_cam.hdg = atoi(shdg);
    if (spit) g_cam.pitch = atof(spit) * 0.1f;
    if (srol) g_cam.roll = atof(srol) * 0.1f;
    if (sdst) g_cam.distM = atoi(sdst);
    if (snam && *snam) {
      while (*snam == ' ' || *snam == ',') snam++;
      strncpy(g_cam.name, snam, sizeof(g_cam.name) - 1);
      g_cam.name[sizeof(g_cam.name) - 1] = '\0';
    }
    if (g_cam.plyIdx != prevPly || g_cam.pov != prevPov) {
      g_lastCamChromeMs = 0;
    }
    if (g_screenMode != SCR_CAM && g_screenMode2 != SCR_CAM) {
      g_screenMode = SCR_CAM;
      g_lastHostMode = SCR_CAM;
    }
    if (g_camRxBuf != nullptr && w == CAM_W && h == CAM_H) {
      g_camRxRemaining = CAM_FRAME_BYTES + 2;
      g_camRxOffset = 0;
      g_camRxStartMs = millis();
    }
    return false;
  }

  if (strncmp(line, "CAMMAP:", 7) == 0) {
    char* savePtr = nullptr;
    char* sply = strtok_r(line + 7, ",", &savePtr);
    char* stot = strtok_r(nullptr, ",", &savePtr);
    char* sgx  = strtok_r(nullptr, ",", &savePtr);
    char* sgz  = strtok_r(nullptr, ",", &savePtr);
    char* sspd = strtok_r(nullptr, ",", &savePtr);
    char* salt = strtok_r(nullptr, ",", &savePtr);
    char* shdg = strtok_r(nullptr, ",", &savePtr);
    char* sdst = strtok_r(nullptr, ",", &savePtr);
    char* snam = strtok_r(nullptr, "", &savePtr);
    if (sply) g_cam.plyIdx = atoi(sply);
    if (stot) g_cam.plyTotal = max(1, atoi(stot));
    if (sgx)  g_cam.gx = atof(sgx);
    if (sgz)  g_cam.gz = atof(sgz);
    g_cam.pov = 14;
    if (sspd) g_cam.spdKmh = atoi(sspd);
    if (salt) g_cam.altM = atoi(salt);
    if (shdg) g_cam.hdg = atoi(shdg);
    if (sdst) g_cam.distM = atoi(sdst);
    if (snam && *snam) {
      while (*snam == ' ' || *snam == ',') snam++;
      strncpy(g_cam.name, snam, sizeof(g_cam.name) - 1);
      g_cam.name[sizeof(g_cam.name) - 1] = '\0';
    }
    g_cam.isMapOnly = true;
    g_cam.isPfdOnly = false;
    g_cam.hasFrame = true;
    g_cam.lastRxMs = millis();
    if (g_screenMode != SCR_CAM && g_screenMode2 != SCR_CAM) {
      g_screenMode = SCR_CAM;
      g_lastHostMode = SCR_CAM;
    }
    return true;
  }

  if (strncmp(line, "CAMPFD:", 7) == 0) {
    char* savePtr = nullptr;
    char* sply = strtok_r(line + 7, ",", &savePtr);
    char* stot = strtok_r(nullptr, ",", &savePtr);
    char* sspd = strtok_r(nullptr, ",", &savePtr);
    char* salt = strtok_r(nullptr, ",", &savePtr);
    char* shdg = strtok_r(nullptr, ",", &savePtr);
    char* spit = strtok_r(nullptr, ",", &savePtr);
    char* srol = strtok_r(nullptr, ",", &savePtr);
    char* sdst = strtok_r(nullptr, ",", &savePtr);
    char* snam = strtok_r(nullptr, "", &savePtr);
    if (sply) g_cam.plyIdx = atoi(sply);
    if (stot) g_cam.plyTotal = max(1, atoi(stot));
    g_cam.pov = 15;
    if (sspd) g_cam.spdKmh = atoi(sspd);
    if (salt) g_cam.altM = atoi(salt);
    if (shdg) g_cam.hdg = atoi(shdg);
    if (spit) g_cam.pitch = atof(spit) * 0.1f;
    if (srol) g_cam.roll = atof(srol) * 0.1f;
    if (sdst) g_cam.distM = atoi(sdst);
    if (snam && *snam) {
      while (*snam == ' ' || *snam == ',') snam++;
      strncpy(g_cam.name, snam, sizeof(g_cam.name) - 1);
      g_cam.name[sizeof(g_cam.name) - 1] = '\0';
    }
    g_cam.isMapOnly = false;
    g_cam.isPfdOnly = true;
    g_cam.hasFrame = true;
    g_cam.lastRxMs = millis();
    if (g_screenMode != SCR_CAM && g_screenMode2 != SCR_CAM) {
      g_screenMode = SCR_CAM;
      g_lastHostMode = SCR_CAM;
    }
    return true;
  }
  return false;
}

static void sendAuxButtonStates() {
  if (AUX_EXTRA_BTN_COUNT <= 0) return;
  for (int i = 0; i < AUX_EXTRA_BTN_COUNT; i++) {
    int bp = g_auxBtnPins[i];
    if (bp < 0) continue;
    int st = (digitalRead(bp) == LOW) ? 1 : 0;
    HOST_SERIAL.print("BTN:");
    HOST_SERIAL.print(i + 1);
    HOST_SERIAL.print(":");
    HOST_SERIAL.println(st);
  }
}

static bool parseAuxLine(char* line) {
  if (strcmp(line, "QBTN") == 0) {
    sendAuxButtonStates();
    return true;
  }
  if (strncmp(line, "BMODE:", 6) == 0) {
    for (int i = 0; i < AUX_MAX_WS_LEDS; i++) {
      g_btnHidMode[i] = 0;
    }
    char* savePtr = nullptr;
    char* pair = strtok_r(line + 6, ";", &savePtr);
    while (pair != nullptr) {
      char* eq = strchr(pair, '=');
      if (eq) {
        *eq = '\0';
        int idx = atoi(pair) - 1;
        int m = atoi(eq + 1);
        if (idx >= 0 && idx < AUX_MAX_WS_LEDS && m >= 0 && m <= 2) {
          g_btnHidMode[idx] = (uint8_t)m;
          if (m != 0 && idx < 32) {
            g_btnHidPulseEnd[idx] = 0;
            g_hidBtnMask &= ~(1UL << idx);
          } else if (m == 0 && idx < AUX_EXTRA_BTN_COUNT && idx < 32) {
            if (g_auxBtnLast[idx] == LOW) g_hidBtnMask |= (1UL << idx);
            else g_hidBtnMask &= ~(1UL << idx);
          }
        }
      }
      pair = strtok_r(nullptr, ";", &savePtr);
    }
    syncEspGamepad(true);
    return true;
  }
  if (strncmp(line, "HPULSE:", 7) == 0) {
    int idx = atoi(line + 7) - 1;
    if (idx >= 0 && idx < AUX_MAX_WS_LEDS && idx < 32) {
      g_hidBtnMask |= (1UL << idx);
      g_btnHidPulseEnd[idx] = millis() + 70UL;
      syncEspGamepad(true);
    }
    return true;
  }
  if (strncmp(line, "BLED:", 5) == 0) {
    for (int i = 0; i < AUX_MAX_WS_LEDS; i++) {
      g_btnLedIdx[i] = -1;
      g_btnLedCol[i] = 2;
      g_btnLedInv[i] = 0;
    }
    if (!g_wsEnabled && AUX_DEFAULT_WS_PIN >= 0) {
      ensureEspWsPin(AUX_DEFAULT_WS_PIN);
    }
    char* savePtr = nullptr;
    char* pair = strtok_r(line + 5, ";", &savePtr);
    while (pair != nullptr) {
      char* eq = strchr(pair, '=');
      if (eq) {
        *eq = '\0';
        int btnIdx = atoi(pair) - 1;
        if (btnIdx >= 0 && btnIdx < AUX_MAX_WS_LEDS) {
          char tmp[24];
          strncpy(tmp, eq + 1, sizeof(tmp) - 1);
          tmp[sizeof(tmp) - 1] = '\0';
          char* sp = nullptr;
          char* p1 = strtok_r(tmp, ",", &sp);
          char* p2 = strtok_r(nullptr, ",", &sp);
          char* p3 = strtok_r(nullptr, ",", &sp);
          int ledIdx = p1 ? (atoi(p1) - 1) : -1;
          int colId  = p2 ? atoi(p2) : 2;
          int inv    = p3 ? atoi(p3) : 0;
          if (ledIdx >= 0 && ledIdx < AUX_MAX_WS_LEDS) {
            g_btnLedIdx[btnIdx] = (int8_t)ledIdx;
            g_btnLedCol[btnIdx] = (uint8_t)((colId >= 1 && colId <= 7) ? colId : 2);
            g_btnLedInv[btnIdx] = (uint8_t)(inv ? 1 : 0);
          }
        }
      }
      pair = strtok_r(nullptr, ";", &savePtr);
    }
    g_wsDirty = true;
    refreshEspWs2812();
    return true;
  }
  if (strncmp(line, "CFG:", 4) == 0) {
    char* savePtr = nullptr;
    char* pair = strtok_r(line + 4, ";", &savePtr);
    while (pair != nullptr) {
      char* eq = strchr(pair, '=');
      if (eq) {
        *eq = '\0';
        const char* k = pair;
        const char* v = eq + 1;
        int pin = atoi(v);
        if (k[0] == 'S' && k[1] >= '1' && k[1] <= '4' && k[2] == '\0') attachServoEsp32(k[1] - '0', pin);
        else if (k[0] == 'M' && k[1] >= '1' && k[1] <= '4' && k[2] == '\0') {
          int idx = k[1] - '1';
          char tmpM[32];
          strncpy(tmpM, v, sizeof(tmpM) - 1);
          tmpM[sizeof(tmpM) - 1] = '\0';
          char* m1 = strtok(tmpM, ",");
          char* m2 = m1 ? strtok(nullptr, ",") : nullptr;
          char* m3 = m2 ? strtok(nullptr, ",") : nullptr;
          int ena = m1 ? atoi(m1) : -1;
          int in1 = m2 ? atoi(m2) : -1;
          int in2 = m3 ? atoi(m3) : -1;
          attachMotorEsp32(idx, ena, in1, in2);
        }
        else if (strcmp(k, "T2") == 0) {
          char tmpT[32];
          strncpy(tmpT, v, sizeof(tmpT) - 1);
          tmpT[sizeof(tmpT) - 1] = '\0';
          char* t1 = strtok(tmpT, ",");
          char* t2 = t1 ? strtok(nullptr, ",") : nullptr;
          char* t3 = t2 ? strtok(nullptr, ",") : nullptr;
          int sck2 = t1 ? atoi(t1) : g_tft2SckPin;
          int mosi2 = t2 ? atoi(t2) : g_tft2MosiPin;
          int cs2 = t3 ? atoi(t3) : -1;
          if (t2) ensureTft2(sck2, mosi2, cs2);
          else if (t1 && atoi(t1) > 0) ensureTft2(TFT_SCK, TFT_MOSI, atoi(t1));
        }
        else if (strcmp(k, "L1") == 0) ensureEspWsPin(pin);
        else if (k[0] == 'B') {
          int idx = atoi(k + 1) - 1;
          if (idx >= 0 && idx < AUX_MAX_B_CH) {
            if (strchr(v, ',') != nullptr) {
              char tmp[32];
              strncpy(tmp, v, sizeof(tmp) - 1);
              tmp[sizeof(tmp) - 1] = '\0';
              char* p1 = strtok(tmp, ",");
              char* p2 = strtok(nullptr, ",");
              char* p3 = strtok(nullptr, ",");
              if (p1) ensureEspWsPin(atoi(p1));
              if (p2) { int ln = atoi(p2); if (ln >= 1 && ln <= AUX_MAX_WS_LEDS) g_bWsIdx[idx] = (uint8_t)(ln - 1); }
              if (p3) { int cl = atoi(p3); if (cl >= 1 && cl <= 7) g_bWsCol[idx] = (uint8_t)cl; }
              g_bModo[idx] = 2;
              g_wsDirty = true;
            } else if (isPinSafeForAux(pin)) {
              g_bModo[idx] = 1;
              g_pinB[idx] = pin;
              pinMode(pin, OUTPUT);
              digitalWrite(pin, g_bVal[idx] ? HIGH : LOW);
            }
          }
        }
      }
      pair = strtok_r(nullptr, ";", &savePtr);
    }
    refreshEspWs2812();
    sendAuxButtonStates();
    return true;
  }

  if (strchr(line, '=') == nullptr) return false;
  bool any = false;
  char* savePtr = nullptr;
  char* pair = strtok_r(line, ";", &savePtr);
  while (pair != nullptr) {
    char* eq = strchr(pair, '=');
    if (eq) {
      *eq = '\0';
      const char* k = pair;
      int val = atoi(eq + 1);
      if (k[0] == 'S' && k[1] >= '1' && k[1] <= '4' && k[2] == '\0') { writeServoEsp32(k[1] - '0', val); any = true; }
      else if (k[0] == 'M' && k[1] >= '1' && k[1] <= '4' && k[2] == '\0') { writeMotorEsp32(k[1] - '1', val); any = true; }
      else if (strcmp(k, "L1") == 0) {
        int c = constrain(val, 0, AUX_MAX_WS_LEDS);
        if (c != g_wsBarCount) { g_wsBarCount = c; g_wsDirty = true; }
        any = true;
      }
      else if (k[0] == 'B') {
        int idx = atoi(k + 1) - 1;
        if (idx >= 0 && idx < AUX_MAX_B_CH) {
          uint8_t nv = (val > 0) ? 1 : 0;
          if (g_bModo[idx] == 0 && g_wsEnabled) {
            g_bModo[idx] = 2;
            g_wsDirty = true;
          }
          if (g_bVal[idx] != nv || g_wsDirty) {
            g_bVal[idx] = nv;
            if (g_bModo[idx] == 1 && g_pinB[idx] >= 0) digitalWrite(g_pinB[idx], nv ? HIGH : LOW);
            else if (g_bModo[idx] == 2) g_wsDirty = true;
          }
          any = true;
        }
      }
    }
    pair = strtok_r(nullptr, ";", &savePtr);
  }
  refreshEspWs2812();
  return any;
}

static void initAuxIo() {
  g_hidBtnMask = 0;
  g_hidBtnSent = 0xFFFFFFFFUL;
  for (int i = 0; i < AUX_MAX_WS_LEDS; i++) {
    g_btnLedIdx[i] = -1; // Por defecto NO sincronizado con botones
    g_btnLedCol[i] = 2;
    g_btnLedInv[i] = 0;
    g_btnHidMode[i] = 0;
    g_btnHidPulseEnd[i] = 0;
  }
  for (int i = 0; i < 4; i++) {
    if (g_pinS[i] >= 0) { int p = g_pinS[i]; g_pinS[i] = -1; attachServoEsp32(i + 1, p); }
  }
  for (int i = 0; i < 4; i++) {
    if (g_pinMEna[i] >= 0) {
      int ena = g_pinMEna[i];
      g_pinMEna[i] = -1;
      attachMotorEsp32(i, ena, g_pinMIn1[i], g_pinMIn2[i]);
    }
  }
  for (int i = 0; i < AUX_EXTRA_BTN_COUNT; i++) {
    int bp = g_auxBtnPins[i];
    if (bp >= 0 && bp != TFT_SCK && bp != TFT_MOSI && bp != TFT_CS && bp != g_tft2SckPin && bp != g_tft2MosiPin && bp != g_tft2CsPin && bp != TFT_DC && bp != TFT_RST && bp != TFT_BLK) {
      pinMode(bp, INPUT_PULLUP);
      g_auxBtnLast[i] = digitalRead(bp);
      g_auxBtnMs[i] = millis();
      if (i < 32 && g_auxBtnLast[i] == LOW) {
        g_hidBtnMask |= (1UL << i);
      }
    } else {
      g_auxBtnLast[i] = HIGH;
    }
  }
  syncEspGamepad(true);
  if (AUX_DEFAULT_WS_PIN >= 0) {
    ensureEspWsPin(AUX_DEFAULT_WS_PIN);
    if (g_wsEnabled) {
      int bootN = max(AUX_EXTRA_BTN_COUNT, 11);
      if (bootN > AUX_MAX_WS_LEDS) bootN = AUX_MAX_WS_LEDS;
      for (int i = 0; i < bootN; i++) g_strip.setPixelColor(i, g_strip.Color(0, 140, 180));
      g_strip.show();
      delay(220);
      g_wsDirty = true;
      refreshEspWs2812();
    }
  }
}

static void pollAuxButtons() {
  unsigned long now = millis();
  bool hidDirty = false;
  for (int i = 0; i < AUX_MAX_WS_LEDS && i < 32; i++) {
    if (g_btnHidPulseEnd[i] > 0 && now >= g_btnHidPulseEnd[i]) {
      g_btnHidPulseEnd[i] = 0;
      g_hidBtnMask &= ~(1UL << i);
      hidDirty = true;
    }
  }
  bool anyChg = false;
  for (int i = 0; i < AUX_EXTRA_BTN_COUNT; i++) {
    int bp = g_auxBtnPins[i];
    if (bp < 0) continue;
    bool r = digitalRead(bp);
    if (r != g_auxBtnLast[i] && (now - g_auxBtnMs[i]) > 40UL) {
      g_auxBtnMs[i] = now;
      g_auxBtnLast[i] = r;
      anyChg = true;
      g_wsDirty = true;
      if (i < 32) {
        if (g_btnHidMode[i] == 0) {
          if (r == LOW) g_hidBtnMask |= (1UL << i);
          else g_hidBtnMask &= ~(1UL << i);
          hidDirty = true;
        } else if (g_btnHidMode[i] == 1) {
          g_hidBtnMask |= (1UL << i);
          g_btnHidPulseEnd[i] = now + 70UL;
          hidDirty = true;
        }
      }
      HOST_SERIAL.print("BTN:");
      HOST_SERIAL.print(i + 1);
      HOST_SERIAL.print(":");
      HOST_SERIAL.println(r == LOW ? 1 : 0);
    }
  }
  if (hidDirty || g_hidBtnMask != g_hidBtnSent) syncEspGamepad();
  if (anyChg) refreshEspWs2812();
}

static void worldToScreen(float wx, float wz, float camX, float camZ, float cosA, float sinA, float mpp, int& sx, int& sy) {
  float dx = (wx - camX) / mpp;
  float dz = (wz - camZ) / mpp;
  float rx = dx * cosA - dz * sinA;
  float ry = dx * sinA + dz * cosA;
  sx = CX + (int)roundf(rx);
  sy = CY - (int)roundf(ry);
}

static void drawAircraftIcon(GFXcanvas16& c, int x, int y, int yOff, float angleDeg, uint16_t fillCol) {
  float rad = angleDeg * (PI / 180.0f);
  float sa = sinf(rad);
  float ca = cosf(rad);

  auto rotX = [&](float lx, float ly) -> int { return x + (int)roundf(lx * ca - ly * sa); };
  auto rotY = [&](float lx, float ly) -> int { return (y - yOff) + (int)roundf(lx * sa + ly * ca); };

  int nx = rotX(0, -10), ny = rotY(0, -10);
  int lwx = rotX(-9, 4), lwy = rotY(-9, 4);
  int rwx = rotX(9, 4),  rwy = rotY(9, 4);
  int tx = rotX(0, 7),   ty = rotY(0, 7);

  c.fillTriangle(nx, ny, lwx, lwy, tx, ty, fillCol);
  c.fillTriangle(nx, ny, rwx, rwy, tx, ty, fillCol);
  c.drawLine(nx, ny, lwx, lwy, COL_TEXT);
  c.drawLine(nx, ny, rwx, rwy, COL_TEXT);
  c.drawLine(lwx, lwy, tx, ty, COL_TEXT);
  c.drawLine(rwx, rwy, tx, ty, COL_TEXT);

  int ltx = rotX(-4, 8), lty = rotY(-4, 8);
  int rtx = rotX(4, 8),  rty = rotY(4, 8);
  c.drawLine(ltx, lty, rtx, rty, COL_TEXT);
}

static bool contactMatchesFilter(char k, int rf) {
  if (rf == RF_AA) return (k == 'P' || k == 'A');
  if (rf == RF_AG) return (k == 'Q' || k == 'G');
  return true;
}

static void drawContactsOverlay(GFXcanvas16& c, int bandY, float cosA, float sinA, float mpp, float mapRotDeg, int rf, int highlightIdx) {
  for (int i = 0; i < g_contactCount; i++) {
    char k = g_contacts[i].kind;
    if (!contactMatchesFilter(k, rf)) continue;
    int px, py;
    worldToScreen(g_contacts[i].x, g_contacts[i].z, g_nav.gx, g_nav.gz, cosA, sinA, mpp, px, py);
    int r2 = (px - CX) * (px - CX) + (py - CY) * (py - CY);
    if (r2 > 106 * 106) continue;

    int ly = py - bandY;
    float relRad = (g_contacts[i].hdg - mapRotDeg) * (PI / 180.0f);
    int vx = px + (int)roundf(sinf(relRad) * 9.0f);
    int vy = ly - (int)roundf(cosf(relRad) * 9.0f);

    if (i == highlightIdx) {
      c.drawLine(CX, CY - bandY, px, ly, COL_ORANGE);
      c.drawRect(px - 7, ly - 7, 15, 15, COL_YELLOW);
    }

    if (k == 'P') { // Jugador en el aire (verde brillante + vector)
      c.drawLine(px, ly, vx, vy, COL_GREEN);
      c.fillCircle(px, ly, 4, COL_GREEN);
      c.drawCircle(px, ly, 5, COL_TEXT);
    } else if (k == 'Q') { // Jugador en tierra/mar (rombo verde)
      c.fillTriangle(px, ly - 5, px - 5, ly, px + 5, ly, COL_GREEN);
      c.fillTriangle(px, ly + 5, px - 5, ly, px + 5, ly, COL_GREEN);
      c.drawCircle(px, ly, 5, COL_TEXT);
    } else if (k == 'A') { // IA Aire (triángulo naranja/rojo + vector)
      c.drawLine(px, ly, vx, vy, COL_ORANGE);
      c.fillTriangle(px, ly - 5, px - 4, ly + 3, px + 4, ly + 3, COL_RED);
      c.drawTriangle(px, ly - 5, px - 4, ly + 3, px + 4, ly + 3, COL_TEXT);
    } else { // IA Tierra / Mar (cuadrado magenta/ámbar)
      c.fillRect(px - 3, ly - 3, 7, 7, (rf == RF_AG) ? COL_ORANGE : COL_MAGENTA);
      c.drawRect(px - 4, ly - 4, 9, 9, COL_TEXT);
    }
  }
}

static void renderMapOrRadar(bool isRadarOnly, int forcedFilter = -1) {
  GFXcanvas16& c = *g_band;
  uint16_t* buf = c.getBuffer();

  const int effRf = isRadarOnly ? ((forcedFilter >= 0) ? forcedFilter : g_radarFilter) : RF_ALL;
  const bool isAG = isRadarOnly && (effRf == RF_AG);
  const float mpp = (g_customZoomMpp >= 5.0f) ? g_customZoomMpp : ZOOM_LEVELS[g_zoomIdx];
  const float mapRotDeg = g_headingUp ? g_nav.heading : 0.0f;
  const float mapAngleRad = mapRotDeg * (PI / 180.0f);
  const float cosA = cosf(mapAngleRad);
  const float sinA = sinf(mapAngleRad);

  const float ox = SP2_WORLD_ORIGIN_X;
  const float oz = SP2_WORLD_ORIGIN_Z;
  const float sxWorld = SP2_WORLD_SIZE_X;
  const float szWorld = SP2_WORLD_SIZE_Z;

  const float invWorldX = (float)(SP2_MAP_W - 1) / sxWorld;
  const float invWorldZ = (float)(SP2_MAP_H - 1) / szWorld;

  const int32_t FP = 4096;
  const float dWx_dsx =  mpp * cosA;
  const float dWz_dsx = -mpp * sinA;
  const float dWx_dsy = -mpp * sinA;
  const float dWz_dsy = -mpp * cosA;
  const int32_t stepU_x = (int32_t)(dWx_dsx * invWorldX * FP);
  const int32_t stepV_x = (int32_t)(-dWz_dsx * invWorldZ * FP);

  // Calcular aeropuerto más cercano y conteo contactos
  float bestDistM = 1e9f;
  int bestIdx = -1;
  for (int i = 0; i < SP2_POI_COUNT; i++) {
    if (!SP2_POIS[i].runway) continue;
    float dx = SP2_POIS[i].x - g_nav.gx;
    float dz = SP2_POIS[i].z - g_nav.gz;
    float dist = sqrtf(dx * dx + dz * dz);
    if (dist < bestDistM) { bestDistM = dist; bestIdx = i; }
  }

  int cntP = 0, cntA = 0, cntG = 0, matchCount = 0;
  float nearestC = 1e9f;
  float nearestBrgDeg = 0.0f;
  int nearestIdx = -1;
  for (int i = 0; i < g_contactCount; i++) {
    char k = g_contacts[i].kind;
    if (k == 'P' || k == 'Q') cntP++;
    else if (k == 'A') cntA++;
    else cntG++;
    if (!contactMatchesFilter(k, effRf)) continue;
    matchCount++;
    float dx = g_contacts[i].x - g_nav.gx;
    float dz = g_contacts[i].z - g_nav.gz;
    float d = sqrtf(dx * dx + dz * dz);
    if (d < nearestC) {
      nearestC = d;
      nearestIdx = i;
      nearestBrgDeg = atan2f(dx, dz) * (180.0f / PI);
      if (nearestBrgDeg < 0.0f) nearestBrgDeg += 360.0f;
    }
  }

  for (int bandY = 0; bandY < SCR_H; bandY += BAND_H) {
    for (int ly = 0; ly < BAND_H; ly++) {
      int sy = bandY + ly;
      int dy = sy - CY;
      int r2 = 118 * 118 - dy * dy;
      if (r2 <= 0) {
        memset(&buf[ly * SCR_W], 0, SCR_W * 2);
        continue;
      }
      int dxMax = (int)sqrtf((float)r2);
      int x0 = CX - dxMax;
      int x1 = CX + dxMax;
      if (x0 > 0) memset(&buf[ly * SCR_W], 0, x0 * 2);
      if (x1 < SCR_W - 1) memset(&buf[ly * SCR_W + x1 + 1], 0, (SCR_W - 1 - x1) * 2);

      if (!isRadarOnly && SP2_MAP_IS_REAL) {
        float startWx = g_nav.gx + (x0 - CX) * dWx_dsx + dy * dWx_dsy;
        float startWz = g_nav.gz + (x0 - CX) * dWz_dsx + dy * dWz_dsy;
        int32_t uFp = (int32_t)(((startWx - ox) * invWorldX) * FP);
        int32_t vFp = (int32_t)(((float)(SP2_MAP_H - 1) - (startWz - oz) * invWorldZ) * FP);
        uint16_t* rowPtr = &buf[ly * SCR_W + x0];
        for (int sx = x0; sx <= x1; sx++) {
          int px = uFp >> 12;
          int py = vFp >> 12;
          if ((unsigned)px < SP2_MAP_W && (unsigned)py < SP2_MAP_H) {
            *rowPtr++ = pgm_read_word(&SP2_MAP_RGB565[py * SP2_MAP_W + px]);
          } else {
            *rowPtr++ = COL_OCEAN;
          }
          uFp += stepU_x;
          vFp += stepV_x;
        }
      } else {
        uint16_t bgCol = isRadarOnly ? (isAG ? COL_AG_BG : COL_RADAR_BG) : COL_OCEAN;
        uint16_t* rowPtr = &buf[ly * SCR_W + x0];
        for (int sx = x0; sx <= x1; sx++) *rowPtr++ = bgCol;
      }
    }

    uint16_t ringCol = isRadarOnly ? (isAG ? COL_AG_LN : COL_RADAR_LN) : COL_RING;
    if (isRadarOnly) {
      c.drawCircle(CX, CY - bandY, 36, ringCol);
      c.drawCircle(CX, CY - bandY, 72, ringCol);
      c.drawCircle(CX, CY - bandY, 108, ringCol);
      c.drawFastHLine(CX - 108, CY - bandY, 216, ringCol);
      c.drawFastVLine(CX, CY - bandY - 108, 216, ringCol);
    } else {
      c.drawCircle(CX, CY - bandY, 60, ringCol);
    }
    c.drawCircle(CX, CY - bandY, 118, ringCol);

    // Estela persistente de todo el vuelo
    if (!isRadarOnly && g_trailCount > 1) {
      int prevSx = 0, prevSy = 0;
      for (int i = 0; i < g_trailCount; i++) {
        int sx, sy;
        worldToScreen(g_trailX[i], g_trailZ[i], g_nav.gx, g_nav.gz, cosA, sinA, mpp, sx, sy);
        if (i > 0 && abs(sx - CX) < 600 && abs(sy - CY) < 600 && abs(prevSx - CX) < 600 && abs(prevSy - CY) < 600) {
          c.drawLine(prevSx, prevSy - bandY, sx, sy - bandY, COL_TRAIL);
        }
        prevSx = sx; prevSy = sy;
      }
    }

    // POIs / Aeropuertos
    for (int i = 0; i < SP2_POI_COUNT; i++) {
      if (isRadarOnly && !SP2_POIS[i].runway) continue;
      int px, py;
      worldToScreen(SP2_POIS[i].x, SP2_POIS[i].z, g_nav.gx, g_nav.gz, cosA, sinA, mpp, px, py);
      int r2 = (px - CX) * (px - CX) + (py - CY) * (py - CY);
      if (r2 <= 104 * 104) {
        if (SP2_POIS[i].runway) {
          c.fillRect(px - 3, py - bandY - 3, 7, 7, COL_YELLOW);
          c.drawRect(px - 4, py - bandY - 4, 9, 9, COL_BG);
        } else {
          c.fillCircle(px, py - bandY, 2, COL_CYAN);
        }
      }
    }

    // Jugadores y contactos Air/Ground (filtrados por modo ALL / A-A / A-G)
    drawContactsOverlay(c, bandY, cosA, sinA, mpp, mapRotDeg, effRf, isAG ? nearestIdx : -1);

    // Brújula exterior
    const char* cardinals[4] = {"N", "E", "S", "W"};
    c.setTextSize(1);
    for (int i = 0; i < 4; i++) {
      float deg = i * 90.0f - mapRotDeg;
      float rad = (deg - 90.0f) * (PI / 180.0f);
      int lx = CX + (int)roundf(cosf(rad) * 110.0f);
      int ly = CY + (int)roundf(sinf(rad) * 110.0f);
      c.setTextColor(i == 0 ? COL_RED : COL_CYAN);
      c.setCursor(lx - 3, ly - bandY - 3);
      c.print(cardinals[i]);
    }

    if (bandY <= CY + 12 && (bandY + BAND_H) >= CY - 12) {
      drawAircraftIcon(c, CX, CY, bandY, g_headingUp ? 0.0f : g_nav.heading, isRadarOnly ? (isAG ? COL_ORANGE : COL_CYAN) : COL_RED);
    }

    if (bandY == 0) {
      c.fillRect(46, 12, 148, 15, COL_BG);
      c.setTextSize(1);
      if (isAG) {
        c.setTextColor(COL_ORANGE);
        c.setCursor(52, 16);
        c.printf("A-G %03d  G:%d  %.1fkm", ((int)roundf(g_nav.heading) % 360 + 360) % 360, matchCount, (108.0f * mpp) / 1000.0f);
      } else if (isRadarOnly) {
        const char* fTag = (effRf == RF_AA) ? "A-A" : "RAD";
        c.setTextColor(COL_CYAN);
        c.setCursor(50, 16);
        c.printf("%s P:%d A:%d G:%d %.0fk", fTag, cntP, cntA, cntG, (108.0f * mpp) / 1000.0f);
      } else {
        c.setTextColor(COL_TEXT);
        c.setCursor(56, 16);
        c.printf("MAP %03d %s Z%d", ((int)roundf(g_nav.heading) % 360 + 360) % 360,
                 g_headingUp ? "HDG" : "NTH", (int)mpp);
      }
    }

    if (bandY <= 224 && (bandY + BAND_H) >= 198) {
      c.fillRect(44, 198 - bandY, 152, 26, COL_BG);
      c.setTextSize(1);
      if (!g_nav.valid || (millis() - g_nav.lastRxMs > 3000)) {
        c.setTextColor(COL_ORANGE);
        c.setCursor(52, 206 - bandY);
        c.print("Esperando telemetria...");
      } else if (isRadarOnly) {
        if (g_nav.warnState == 2) {
          c.setTextColor(COL_RED); c.setCursor(68, 201 - bandY); c.print("!! RWR LOCKED !!");
        } else if (g_nav.warnState == 1) {
          c.setTextColor(COL_ORANGE); c.setCursor(68, 201 - bandY); c.print("! RWR ACQUIRING !");
        } else if (isAG) {
          c.setTextColor(COL_ORANGE); c.setCursor(48, 201 - bandY);
          if (matchCount > 0) c.printf("A-G %.1fkm BRG%03d (%d)", nearestC / 1000.0f, (int)roundf(nearestBrgDeg) % 360, matchCount);
          else c.print("A-G sin blancos (0)");
        } else {
          c.setTextColor(COL_CYAN); c.setCursor(52, 201 - bandY);
          if (matchCount > 0) c.printf("Cerca: %.1f km  (%d)", nearestC / 1000.0f, matchCount);
          else c.print("Radar limpio (0 tgt)");
        }
        c.setTextColor(isAG ? COL_YELLOW : COL_TEXT);
        c.setCursor(48, 213 - bandY);
        if (isAG) {
          c.printf("AGL:%4.0fm  PIT:%+3.0f %s", g_nav.altAgl, g_nav.pitch, g_nav.gearDown ? "GR" : "--");
        } else {
          c.printf("THR %3d%% FUEL %3d%% %s", g_nav.throttlePct, g_nav.fuelPct, g_nav.gearDown ? "GR" : "--");
        }
      } else {
        c.setTextColor(COL_CYAN);
        c.setCursor(52, 201 - bandY);
        c.printf("%4.0f km/h  %5.0f m", g_nav.speedKmh, g_nav.altMsl);
        c.setCursor(52, 213 - bandY);
        if (bestIdx >= 0) {
          c.setTextColor(COL_YELLOW);
          c.printf("%.11s %.1fkm", SP2_POIS[bestIdx].name, bestDistM / 1000.0f);
        }
      }
    }

    tft.drawRGBBitmap(0, bandY, buf, SCR_W, BAND_H);
  }
}

static void renderPfdScreen() {
  GFXcanvas16& c = *g_band;
  uint16_t* buf = c.getBuffer();

  const float rollRad = g_nav.roll * (PI / 180.0f);
  const float sinR = sinf(rollRad);
  const float cosR = cosf(rollRad);
  const float pitchPx = g_nav.pitch * 2.2f;

  for (int bandY = 0; bandY < SCR_H; bandY += BAND_H) {
    for (int ly = 0; ly < BAND_H; ly++) {
      int sy = bandY + ly;
      int dy = sy - CY;
      int r2 = 118 * 118 - dy * dy;
      if (r2 <= 0) {
        memset(&buf[ly * SCR_W], 0, SCR_W * 2);
        continue;
      }
      int dxMax = (int)sqrtf((float)r2);
      int x0 = CX - dxMax;
      int x1 = CX + dxMax;
      if (x0 > 0) memset(&buf[ly * SCR_W], 0, x0 * 2);
      if (x1 < SCR_W - 1) memset(&buf[ly * SCR_W + x1 + 1], 0, (SCR_W - 1 - x1) * 2);

      uint16_t* rowPtr = &buf[ly * SCR_W + x0];
      for (int sx = x0; sx <= x1; sx++) {
        float dx = (float)(sx - CX);
        float rotY = -dx * sinR + (float)dy * cosR - pitchPx;
        *rowPtr++ = (rotY <= 0.0f) ? COL_SKY : COL_GROUND;
      }
    }

    // Línea del horizonte + escalera de cabeceo
    for (int deg = -30; deg <= 30; deg += 10) {
      float offY = (float)deg * 2.2f - pitchPx;
      float halfW = (deg == 0) ? 95.0f : 24.0f;
      // En espacio rotado por rollRad: (x', offY) -> pantalla (CX + x'*cosR - offY*sinR, CY + x'*sinR + offY*cosR)
      float x1p = -halfW, x2p = halfW;
      int sx1 = CX + (int)roundf(x1p * cosR + offY * sinR);
      int sy1 = CY + (int)roundf(x1p * sinR - offY * cosR);
      int sx2 = CX + (int)roundf(x2p * cosR + offY * sinR);
      int sy2 = CY + (int)roundf(x2p * sinR - offY * cosR);
      c.drawLine(sx1, sy1 - bandY, sx2, sy2 - bandY, COL_TEXT);
    }

    // Símbolo fijo del avión en el centro
    c.drawFastHLine(CX - 28, CY - bandY, 18, COL_YELLOW);
    c.drawFastHLine(CX + 10, CY - bandY, 18, COL_YELLOW);
    c.drawFastVLine(CX - 10, CY - bandY, 6, COL_YELLOW);
    c.drawFastVLine(CX + 10, CY - bandY, 6, COL_YELLOW);
    c.fillCircle(CX, CY - bandY, 2, COL_YELLOW);
    c.drawCircle(CX, CY - bandY, 118, COL_RING);

    // Cajas laterales velocidad / altitud
    if (bandY <= 136 && (bandY + BAND_H) >= 102) {
      c.fillRect(10, 104 - bandY, 54, 28, COL_BG);
      c.drawRect(10, 104 - bandY, 54, 28, COL_CYAN);
      c.setTextSize(1);
      c.setTextColor(COL_TEXT);
      c.setCursor(14, 108 - bandY); c.printf("%4.0f", g_nav.speedKmh);
      c.setTextColor(COL_CYAN);
      c.setCursor(14, 120 - bandY); c.printf("M%.2f", g_nav.mach);

      c.fillRect(176, 104 - bandY, 54, 28, COL_BG);
      c.drawRect(176, 104 - bandY, 54, 28, COL_CYAN);
      c.setTextColor(COL_TEXT);
      c.setCursor(180, 108 - bandY); c.printf("%5.0f", g_nav.altMsl);
      c.setTextColor(COL_GREEN);
      c.setCursor(180, 120 - bandY); c.printf("G%4.0f", g_nav.altAgl);
    }

    if (bandY == 0) {
      c.fillRect(66, 12, 108, 16, COL_BG);
      c.setTextSize(1);
      c.setTextColor(g_nav.warnState == 2 ? COL_RED : (g_nav.warnState == 1 ? COL_ORANGE : COL_TEXT));
      c.setCursor(74, 16);
      c.printf("PFD  HDG %03d", ((int)roundf(g_nav.heading) % 360 + 360) % 360);
    }

    if (bandY <= 224 && (bandY + BAND_H) >= 198) {
      c.fillRect(52, 200 - bandY, 136, 22, COL_BG);
      c.setTextSize(1);
      c.setTextColor(COL_YELLOW);
      c.setCursor(58, 204 - bandY);
      c.printf("THR %3d%%  FUEL %3d%%", g_nav.throttlePct, g_nav.fuelPct);
      c.setTextColor(g_nav.gearDown ? COL_GREEN : COL_CYAN);
      c.setCursor(76, 214 - bandY);
      c.printf("GEAR:%s", g_nav.gearDown ? "DN" : "UP");
    }

    tft.drawRGBBitmap(0, bandY, buf, SCR_W, BAND_H);
  }
}

static void renderGaugeScreen() {
  GFXcanvas16& c = *g_band;
  uint16_t* buf = c.getBuffer();

  float span = g_gaugeMax - g_gaugeMin;
  if (fabsf(span) < 0.001f) span = 100.0f;
  float norm = (g_gaugeVal - g_gaugeMin) / span;
  if (norm < 0.0f) norm = 0.0f;
  if (norm > 1.0f) norm = 1.0f;

  // Barrido de 270 grados: desde 135° (abajo-izq) hasta 405° (abajo-der)
  const float startDeg = 135.0f;
  const float sweepDeg = 270.0f;
  float needleRad = (startDeg + norm * sweepDeg) * (PI / 180.0f);
  int nxTip = CX + (int)roundf(cosf(needleRad) * 88.0f);
  int nyTip = CY + (int)roundf(sinf(needleRad) * 88.0f);
  int nxTail = CX - (int)roundf(cosf(needleRad) * 16.0f);
  int nyTail = CY - (int)roundf(sinf(needleRad) * 16.0f);
  float perpRad = needleRad + (PI * 0.5f);
  int pxOff = (int)roundf(cosf(perpRad) * 3.0f);
  int pyOff = (int)roundf(sinf(perpRad) * 3.0f);

  uint16_t valCol = (norm > 0.85f) ? COL_RED : ((norm > 0.65f) ? COL_YELLOW : COL_GREEN);

  for (int bandY = 0; bandY < SCR_H; bandY += BAND_H) {
    c.fillScreen(0x0841);
    c.drawCircle(CX, CY - bandY, 118, COL_RING);
    c.drawCircle(CX, CY - bandY, 117, COL_RING);
    c.drawCircle(CX, CY - bandY, 96, 0x2124);

    // Marcas de escala (cada 5%, mayores cada 25%)
    for (int i = 0; i <= 20; i++) {
      float f = (float)i / 20.0f;
      float a = (startDeg + f * sweepDeg) * (PI / 180.0f);
      int rIn = (i % 5 == 0) ? 94 : 102;
      int rOut = 112;
      int x1 = CX + (int)roundf(cosf(a) * rIn);
      int y1 = CY + (int)roundf(sinf(a) * rIn) - bandY;
      int x2 = CX + (int)roundf(cosf(a) * rOut);
      int y2 = CY + (int)roundf(sinf(a) * rOut) - bandY;
      uint16_t tc = (f <= norm) ? valCol : ((i % 5 == 0) ? COL_TEXT : COL_RING);
      c.drawLine(x1, y1, x2, y2, tc);
      if (i % 5 == 0) {
        c.drawLine(x1 + 1, y1, x2 + 1, y2, tc);
      }
    }

    // Aguja triangular + eje central
    c.fillTriangle(
      nxTip, nyTip - bandY,
      nxTail + pxOff, nyTail + pyOff - bandY,
      nxTail - pxOff, nyTail - pyOff - bandY,
      COL_RED
    );
    c.drawLine(CX, CY - bandY, nxTip, nyTip - bandY, COL_YELLOW);
    c.fillCircle(CX, CY - bandY, 8, COL_RING);
    c.fillCircle(CX, CY - bandY, 4, COL_TEXT);

    // Título arriba
    if (bandY <= 68 && (bandY + BAND_H) >= 42) {
      c.setTextSize(1);
      c.setTextColor(COL_CYAN);
      int tw = strlen(g_gaugeTitle) * 6;
      int tx = CX - (tw / 2);
      if (tx < 24) tx = 24;
      c.setCursor(tx, 52 - bandY);
      c.print(g_gaugeTitle);
    }

    // Lectura digital grande abajo
    if (bandY <= 205 && (bandY + BAND_H) >= 145) {
      char vtxt[20];
      if (fabsf(g_gaugeVal) >= 100.0f) snprintf(vtxt, sizeof(vtxt), "%.0f", g_gaugeVal);
      else snprintf(vtxt, sizeof(vtxt), "%.1f", g_gaugeVal);
      c.setTextSize(2);
      c.setTextColor(valCol);
      int vw = strlen(vtxt) * 12;
      c.setCursor(CX - (vw / 2), 162 - bandY);
      c.print(vtxt);

      c.setTextSize(1);
      c.setTextColor(COL_TEXT);
      c.setCursor(52, 192 - bandY);
      c.printf("MIN %.0f", g_gaugeMin);
      c.setCursor(134, 192 - bandY);
      c.printf("MAX %.0f", g_gaugeMax);
    }

    tft.drawRGBBitmap(0, bandY, buf, SCR_W, BAND_H);
  }
}

static float parseRunwayHeadingDeg(const char* name) {
  if (!name || strstr(name, "Helipad") != nullptr || strstr(name, "Ship") != nullptr) return -1.0f;
  const char* p = name;
  while (*p) p++;
  // Retroceder desde el final para detectar número de pista al final (ej. "04L", "18", "22", "34")
  while (p > name && (p[-1] == 'L' || p[-1] == 'R' || p[-1] == 'C')) p--;
  const char* endDig = p;
  while (p > name && p[-1] >= '0' && p[-1] <= '9') p--;
  if (p < endDig && (endDig - p) <= 2) {
    int r = atoi(p);
    if (r >= 1 && r <= 36) return (float)(r * 10);
  }
  return -1.0f;
}

static int getRunwayPoiIndex(int& outSelOrd, int& outTotal, bool& outIsAuto) {
  outTotal = countRunways();
  if (outTotal <= 0) {
    outSelOrd = 0;
    outIsAuto = true;
    return -1;
  }
  if (g_rwyManualIdx >= 0 && g_rwyManualIdx < outTotal) {
    outIsAuto = false;
    outSelOrd = g_rwyManualIdx + 1;
    int seen = 0;
    for (int i = 0; i < SP2_POI_COUNT; i++) {
      if (!SP2_POIS[i].runway) continue;
      if (seen == g_rwyManualIdx) return i;
      seen++;
    }
  }
  outIsAuto = true;
  int bestPoi = -1;
  int bestOrd = 0;
  float bestD2 = 1e30f;
  int seen = 0;
  for (int i = 0; i < SP2_POI_COUNT; i++) {
    if (!SP2_POIS[i].runway) continue;
    float dx = SP2_POIS[i].x - g_nav.gx;
    float dz = SP2_POIS[i].z - g_nav.gz;
    float d2 = dx * dx + dz * dz;
    if (d2 < bestD2) {
      bestD2 = d2;
      bestPoi = i;
      bestOrd = seen;
    }
    seen++;
  }
  outSelOrd = bestOrd + 1;
  return bestPoi;
}

static void renderRunwayScreen() {
  GFXcanvas16& c = *g_band;
  uint16_t* buf = c.getBuffer();

  int selOrd = 0, totalRwy = 0;
  bool isAuto = true;
  int poiIdx = getRunwayPoiIndex(selOrd, totalRwy, isAuto);

  const char* rwyName = (poiIdx >= 0) ? SP2_POIS[poiIdx].name : "SIN PISTAS";
  float dx = (poiIdx >= 0) ? (SP2_POIS[poiIdx].x - g_nav.gx) : 0.0f;
  float dz = (poiIdx >= 0) ? (SP2_POIS[poiIdx].z - g_nav.gz) : 1000.0f;
  float distM = hypotf(dx, dz);
  float brgDeg = atan2f(dx, dz) * (180.0f / PI);
  if (brgDeg < 0.0f) brgDeg += 360.0f;

  float hdgDeg = fmodf(g_nav.heading, 360.0f);
  if (hdgDeg < 0.0f) hdgDeg += 360.0f;
  float relBrg = brgDeg - hdgDeg;
  while (relBrg > 180.0f) relBrg -= 360.0f;
  while (relBrg < -180.0f) relBrg += 360.0f;

  float rwyHdg = (poiIdx >= 0) ? parseRunwayHeadingDeg(rwyName) : -1.0f;
  float relRad = (relBrg - 90.0f) * (PI / 180.0f);

  for (int bandY = 0; bandY < SCR_H; bandY += BAND_H) {
    c.fillScreen(0x00A1);
    c.drawCircle(CX, CY - bandY, 118, COL_RING);
    c.drawCircle(CX, CY - bandY, 82, 0x1A48);
    c.drawCircle(CX, CY - bandY, 44, 0x1A48);

    // Brújula rotada al rumbo del avión
    const char* cardinals[4] = {"N", "E", "S", "W"};
    c.setTextSize(1);
    for (int i = 0; i < 4; i++) {
      float a = ((i * 90.0f - hdgDeg) - 90.0f) * (PI / 180.0f);
      int lx = CX + (int)roundf(cosf(a) * 107.0f);
      int ly = CY + (int)roundf(sinf(a) * 107.0f);
      c.setTextColor(i == 0 ? COL_RED : COL_CYAN);
      c.setCursor(lx - 3, ly - bandY - 3);
      c.print(cardinals[i]);
    }

    // Símbolo de pista en su posición/orientación relativa respecto al avión
    int tDistPx = (int)min(66.0f, distM / 120.0f);
    int rCx = CX + (int)roundf(cosf(relRad) * (float)tDistPx);
    int rCy = CY + (int)roundf(sinf(relRad) * (float)tDistPx);
    if (rwyHdg >= 0.0f) {
      float rRot = (rwyHdg - hdgDeg - 90.0f) * (PI / 180.0f);
      float ux = cosf(rRot), uy = sinf(rRot);
      float vx = -uy, vy = ux;
      int len = 26, hw = 5;
      int p1x = rCx + (int)roundf(ux * len + vx * hw), p1y = rCy + (int)roundf(uy * len + vy * hw) - bandY;
      int p2x = rCx + (int)roundf(ux * len - vx * hw), p2y = rCy + (int)roundf(uy * len - vy * hw) - bandY;
      int p3x = rCx + (int)roundf(-ux * len - vx * hw), p3y = rCy + (int)roundf(-uy * len - vy * hw) - bandY;
      int p4x = rCx + (int)roundf(-ux * len + vx * hw), p4y = rCy + (int)roundf(-uy * len + vy * hw) - bandY;
      c.fillTriangle(p1x, p1y, p2x, p2y, p3x, p3y, 0x3186);
      c.fillTriangle(p1x, p1y, p3x, p3y, p4x, p4y, 0x3186);
      c.drawLine(p1x, p1y, p2x, p2y, COL_GREEN);
      c.drawLine(p2x, p2y, p3x, p3y, COL_TEXT);
      c.drawLine(p3x, p3y, p4x, p4y, COL_YELLOW);
      c.drawLine(p4x, p4y, p1x, p1y, COL_TEXT);
      c.drawLine(rCx - (int)roundf(ux * 18), rCy - (int)roundf(uy * 18) - bandY,
                 rCx + (int)roundf(ux * 18), rCy + (int)roundf(uy * 18) - bandY, COL_TEXT);
    } else {
      c.drawCircle(rCx, rCy - bandY, 8, COL_GREEN);
      c.drawFastHLine(rCx - 11, rCy - bandY, 22, COL_GREEN);
      c.drawFastVLine(rCx, rCy - bandY - 11, 22, COL_GREEN);
    }

    // Línea de rumbo directo + flecha hacia la pista en el anillo exterior
    c.drawLine(CX, CY - bandY, rCx, rCy - bandY, 0x04E0);
    int ax = CX + (int)roundf(cosf(relRad) * 92.0f);
    int ay = CY + (int)roundf(sinf(relRad) * 92.0f);
    float perp = relRad + PI * 0.5f;
    int bx1 = CX + (int)roundf(cosf(relRad) * 76.0f + cosf(perp) * 7.0f);
    int by1 = CY + (int)roundf(sinf(relRad) * 76.0f + sinf(perp) * 7.0f);
    int bx2 = CX + (int)roundf(cosf(relRad) * 76.0f - cosf(perp) * 7.0f);
    int by2 = CY + (int)roundf(sinf(relRad) * 76.0f - sinf(perp) * 7.0f);
    uint16_t ptrCol = (fabsf(relBrg) <= 8.0f) ? COL_GREEN : COL_YELLOW;
    c.fillTriangle(ax, ay - bandY, bx1, by1 - bandY, bx2, by2 - bandY, ptrCol);

    // Icono fijo del avión en el centro
    if (bandY <= CY + 12 && (bandY + BAND_H) >= CY - 12) {
      drawAircraftIcon(c, CX, CY, bandY, 0.0f, COL_CYAN);
    }

    // Cabecera: Nombre de pista + modo AUTO/manual
    if (bandY == 0) {
      c.fillRect(36, 10, 168, 26, COL_BG);
      c.drawRect(36, 10, 168, 26, COL_RING);
      c.setTextSize(1);
      c.setTextColor(isAuto ? COL_GREEN : COL_CYAN);
      c.setCursor(44, 14);
      if (isAuto) c.printf("AUTO RWY (%d/%d)", selOrd, totalRwy);
      else c.printf("PISTA (%d/%d)", selOrd, totalRwy);
      c.setTextColor(COL_YELLOW);
      c.setCursor(44, 25);
      c.printf("%.24s", rwyName);
    }

    // Pie: Distancia, Rumbo, Giro IZQ/DER y AGL/Tren
    if (bandY <= 230 && (bandY + BAND_H) >= 190) {
      c.fillRect(40, 192 - bandY, 160, 36, COL_BG);
      c.drawRect(40, 192 - bandY, 160, 36, COL_RING);
      c.setTextSize(1);
      c.setTextColor(COL_TEXT);
      c.setCursor(48, 196 - bandY);
      if (distM >= 1000.0f) c.printf("DIST %.1fkm BRG %03d", distM / 1000.0f, (int)roundf(brgDeg) % 360);
      else c.printf("DIST %4.0fm  BRG %03d", distM, (int)roundf(brgDeg) % 360);

      c.setCursor(48, 207 - bandY);
      if (fabsf(relBrg) <= 6.0f) {
        c.setTextColor(COL_GREEN);
        c.print("== ENFILADO PISTA ==");
      } else if (relBrg < 0.0f) {
        c.setTextColor(COL_YELLOW);
        c.printf("<< IZQ %3d deg", (int)roundf(-relBrg));
      } else {
        c.setTextColor(COL_YELLOW);
        c.printf("DER %3d deg >>", (int)roundf(relBrg));
      }

      c.setTextColor((!g_nav.gearDown && g_nav.altAgl < 150.0f) ? COL_ORANGE : COL_CYAN);
      c.setCursor(48, 218 - bandY);
      c.printf("AGL:%4.0fm  GEAR:%s", g_nav.altAgl, g_nav.gearDown ? "DN" : "UP");
    }

    tft.drawRGBBitmap(0, bandY, buf, SCR_W, BAND_H);
  }
}

static void renderCamMapScreen() {
  GFXcanvas16& c = *g_band;
  uint16_t* buf = c.getBuffer();

  const float ox = SP2_WORLD_ORIGIN_X;
  const float oz = SP2_WORLD_ORIGIN_Z;
  const float invWorldX = (float)(SP2_MAP_W - 1) / SP2_WORLD_SIZE_X;
  const float invWorldZ = (float)(SP2_MAP_H - 1) / SP2_WORLD_SIZE_Z;
  const int32_t FP = 4096;

  float dx = g_cam.gx - g_nav.gx;
  float dz = g_cam.gz - g_nav.gz;
  float distM = hypotf(dx, dz);
  float brgDeg = atan2f(dx, dz) * (180.0f / PI);
  if (brgDeg < 0.0f) brgDeg += 360.0f;

  bool showBoth = (g_cam.plyIdx > 0 && g_nav.valid && distM <= 26000.0f);
  float camX = showBoth ? (0.5f * (g_cam.gx + g_nav.gx)) : g_cam.gx;
  float camZ = showBoth ? (0.5f * (g_cam.gz + g_nav.gz)) : g_cam.gz;
  float mpp  = showBoth ? constrain(distM * 0.0095f, 25.0f, 320.0f) : 35.0f;
  const int32_t stepU_x = (int32_t)(mpp * invWorldX * FP);

  int px, py, ux, uy;
  worldToScreen(g_cam.gx, g_cam.gz, camX, camZ, 1.0f, 0.0f, mpp, px, py);
  worldToScreen(g_nav.gx, g_nav.gz, camX, camZ, 1.0f, 0.0f, mpp, ux, uy);

  for (int bandY = 0; bandY < SCR_H; bandY += BAND_H) {
    for (int ly = 0; ly < BAND_H; ly++) {
      int sy = bandY + ly;
      int dy = sy - CY;
      int r2 = 118 * 118 - dy * dy;
      if (r2 <= 0) {
        memset(&buf[ly * SCR_W], 0, SCR_W * 2);
        continue;
      }
      int dxMax = (int)sqrtf((float)r2);
      int x0 = CX - dxMax;
      int x1 = CX + dxMax;
      if (x0 > 0) memset(&buf[ly * SCR_W], 0, x0 * 2);
      if (x1 < SCR_W - 1) memset(&buf[ly * SCR_W + x1 + 1], 0, (SCR_W - 1 - x1) * 2);

      uint16_t* rowPtr = &buf[ly * SCR_W + x0];
      if (SP2_MAP_IS_REAL) {
        float startWx = camX + (x0 - CX) * mpp;
        float startWz = camZ - dy * mpp;
        int32_t uFp = (int32_t)(((startWx - ox) * invWorldX) * FP);
        int32_t pyTex = (int32_t)((float)(SP2_MAP_H - 1) - (startWz - oz) * invWorldZ);
        if ((unsigned)pyTex < SP2_MAP_H) {
          int rowBase = pyTex * SP2_MAP_W;
          for (int sx = x0; sx <= x1; sx++) {
            int tx = uFp >> 12;
            *rowPtr++ = ((unsigned)tx < SP2_MAP_W) ? pgm_read_word(&SP2_MAP_RGB565[rowBase + tx]) : COL_OCEAN;
            uFp += stepU_x;
          }
        } else {
          for (int sx = x0; sx <= x1; sx++) *rowPtr++ = COL_OCEAN;
        }
      } else {
        for (int sx = x0; sx <= x1; sx++) *rowPtr++ = COL_OCEAN;
      }
    }

    c.drawCircle(CX, CY - bandY, 118, COL_RING);
    c.drawCircle(CX, CY - bandY, 72, COL_GRID);

    if (bandY == 0) {
      c.setTextSize(1);
      c.setTextColor(COL_RED);
      c.setCursor(CX - 3, 42);
      c.print("N");
    }

    if (g_cam.plyIdx > 0 && g_nav.valid) {
      if (showBoth) {
        c.drawLine(ux, uy - bandY, px, py - bandY, COL_YELLOW);
        drawAircraftIcon(c, ux, uy, bandY, g_nav.heading, COL_CYAN);
      } else {
        float toMeRad = atan2f(-dx, -dz) - PI * 0.5f;
        int ax = CX + (int)roundf(cosf(toMeRad) * 102.0f);
        int ay = CY + (int)roundf(sinf(toMeRad) * 102.0f);
        c.fillCircle(ax, ay - bandY, 4, COL_CYAN);
      }
    }

    c.drawCircle(px, py - bandY, 13, COL_YELLOW);
    drawAircraftIcon(c, px, py, bandY, (float)g_cam.hdg, (g_cam.plyIdx == 0) ? COL_CYAN : COL_MAGENTA);

    if (bandY == 0) {
      c.fillRect(36, 14, 168, 24, COL_BG);
      c.drawRect(36, 14, 168, 24, COL_RING);
      c.setTextSize(1);
      c.setTextColor(COL_GREEN);
      c.setCursor(44, 18);
      if (g_cam.plyIdx == 0) {
        if (g_cam.plyTotal <= 1) c.printf("MAP  MIO      HDG%03d", g_cam.hdg);
        else c.printf("MAP  MIO %d/%d  HDG%03d", 1, g_cam.plyTotal, g_cam.hdg);
      } else {
        c.printf("MAP  JUG %d/%d  HDG%03d", g_cam.plyIdx + 1, g_cam.plyTotal, g_cam.hdg);
      }
      c.setTextColor(COL_CYAN);
      c.setCursor(44, 28);
      c.printf("%.22s", g_cam.name);
    }

    if (bandY <= 216 && (bandY + BAND_H) >= 184) {
      c.fillRect(42, 186 - bandY, 156, 26, COL_BG);
      c.drawRect(42, 186 - bandY, 156, 26, COL_RING);
      c.setTextSize(1);
      c.setTextColor(COL_TEXT);
      c.setCursor(48, 190 - bandY);
      c.printf("%4dkm/h  %5dm", g_cam.spdKmh, g_cam.altM);
      c.setTextColor(COL_YELLOW);
      c.setCursor(48, 201 - bandY);
      int showDist = (g_cam.plyIdx == 0) ? 0 : (int)roundf(distM);
      if (showDist >= 1000) c.printf("DIST %.1fkm  BRG %03d", showDist / 1000.0f, (int)roundf(brgDeg) % 360);
      else c.printf("DIST %4dm   BRG %03d", showDist, (int)roundf(brgDeg) % 360);
    }

    tft.drawRGBBitmap(0, bandY, buf, SCR_W, BAND_H);
  }
}

static void renderCamScreen() {
  GFXcanvas16& c = *g_band;
  uint16_t* buf = c.getBuffer();

  bool stale = !g_cam.hasFrame || (millis() - g_cam.lastRxMs > 4500UL);
  if (stale || (!g_cam.isPfdOnly && !g_cam.isMapOnly && g_camBuf == nullptr)) {
    g_lastFullScreenMode = -1;
    g_lastCamSubMode = -1;
    for (int bandY = 0; bandY < SCR_H; bandY += BAND_H) {
      c.fillScreen(COL_BG);
      c.drawCircle(CX, CY - bandY, 118, COL_RING);
      if (bandY <= 140 && (bandY + BAND_H) >= 84) {
        c.setTextSize(1);
        c.setTextColor(COL_CYAN);
        c.setCursor(62, 92 - bandY);
        c.print("CAMARA OTRO JUGADOR");
        c.setTextColor(COL_ORANGE);
        c.setCursor(52, 110 - bandY);
        c.print("Esperando video SP2...");
        c.setTextColor(COL_TEXT);
        c.setCursor(44, 128 - bandY);
        c.print("2xBOOT: Sig  Largo: Vista");
      }
      tft.drawRGBBitmap(0, bandY, buf, SCR_W, BAND_H);
    }
    return;
  }

  if (g_cam.isMapOnly) {
    g_lastFullScreenMode = SCR_CAM;
    g_lastCamSubMode = 2;
    renderCamMapScreen();
    return;
  }

  unsigned long nowMs = millis();
  if (!g_cam.isPfdOnly && g_lastFullScreenMode == SCR_CAM && g_lastCamSubMode == 0 && (nowMs - g_lastCamChromeMs) < 400UL) {
    // Refresco rápido parcial SPI únicamente de la miniatura 112x84 (9.408 px < 11.520 px del buffer)
    for (int i = 0; i < CAM_FRAME_BYTES; i++) {
      buf[i] = g_gray565[g_camBuf[i]];
    }
    const int rcx = CAM_W / 2;
    const int rcy = CAM_H / 2;
    for (int dx = 5; dx <= 10; dx++) {
      buf[rcy * CAM_W + (rcx - dx)] = COL_YELLOW;
      buf[rcy * CAM_W + (rcx + dx)] = COL_YELLOW;
    }
    for (int dy = 3; dy <= 6; dy++) {
      buf[(rcy - dy) * CAM_W + rcx] = COL_YELLOW;
      buf[(rcy + dy) * CAM_W + rcx] = COL_YELLOW;
    }
    tft.drawRGBBitmap(CAM_X0, CAM_Y0, buf, CAM_W, CAM_H);
    return;
  }

  const float rollRad = g_cam.roll * (PI / 180.0f);
  const float sinR = sinf(rollRad);
  const float cosR = cosf(rollRad);
  const float pitchPx = g_cam.pitch * 2.2f;
  const int retY = CAM_Y0 + (CAM_H / 2);

  for (int bandY = 0; bandY < SCR_H; bandY += BAND_H) {
    if (g_cam.isPfdOnly) {
      for (int ly = 0; ly < BAND_H; ly++) {
        int sy = bandY + ly;
        int dy = sy - CY;
        int r2 = 118 * 118 - dy * dy;
        if (r2 <= 0) {
          memset(&buf[ly * SCR_W], 0, SCR_W * 2);
          continue;
        }
        int dxMax = (int)sqrtf((float)r2);
        int x0 = CX - dxMax;
        int x1 = CX + dxMax;
        if (x0 > 0) memset(&buf[ly * SCR_W], 0, x0 * 2);
        if (x1 < SCR_W - 1) memset(&buf[ly * SCR_W + x1 + 1], 0, (SCR_W - 1 - x1) * 2);

        uint16_t* rowPtr = &buf[ly * SCR_W + x0];
        for (int sx = x0; sx <= x1; sx++) {
          float dx = (float)(sx - CX);
          float rotY = -dx * sinR + (float)dy * cosR - pitchPx;
          *rowPtr++ = (rotY <= 0.0f) ? COL_SKY : COL_GROUND;
        }
      }

      for (int deg = -20; deg <= 20; deg += 10) {
        float offY = (float)deg * 2.2f - pitchPx;
        float halfW = (deg == 0) ? 90.0f : 22.0f;
        int sx1 = CX + (int)roundf(-halfW * cosR + offY * sinR);
        int sy1 = CY + (int)roundf(-halfW * sinR - offY * cosR);
        int sx2 = CX + (int)roundf(halfW * cosR + offY * sinR);
        int sy2 = CY + (int)roundf(halfW * sinR - offY * cosR);
        c.drawLine(sx1, sy1 - bandY, sx2, sy2 - bandY, COL_TEXT);
      }

      c.drawFastHLine(CX - 18, CY - bandY, 12, COL_YELLOW);
      c.drawFastHLine(CX + 6, CY - bandY, 12, COL_YELLOW);
      c.drawFastVLine(CX, CY - bandY - 8, 5, COL_YELLOW);
      c.drawFastVLine(CX, CY - bandY + 4, 5, COL_YELLOW);
    } else {
      c.fillScreen(COL_BG);

      // Copia 1:1 nativa (112x84 escala de grises -> RGB565 LUT) sin reescalado
      for (int ly = 0; ly < BAND_H; ly++) {
        int sy = bandY + ly;
        if (sy >= CAM_Y0 && sy < (CAM_Y0 + CAM_H)) {
          const uint8_t* srcRow = &g_camBuf[(sy - CAM_Y0) * CAM_W];
          uint16_t* dstRow = &buf[ly * SCR_W + CAM_X0];
          for (int x = 0; x < CAM_W; x++) {
            dstRow[x] = g_gray565[srcRow[x]];
          }
        }
      }

      // Marco MFD y esquinas cian alrededor de la miniatura 1:1
      c.drawRect(CAM_X0 - 2, CAM_Y0 - 2 - bandY, CAM_W + 4, CAM_H + 4, COL_RING);
      int rx0 = CAM_X0 - 2;
      int rx1 = CAM_X0 + CAM_W + 1;
      int ry0 = CAM_Y0 - 2 - bandY;
      int ry1 = CAM_Y0 + CAM_H + 1 - bandY;
      c.drawFastHLine(rx0, ry0, 10, COL_CYAN);
      c.drawFastVLine(rx0, ry0, 10, COL_CYAN);
      c.drawFastHLine(rx1 - 9, ry0, 10, COL_CYAN);
      c.drawFastVLine(rx1, ry0, 10, COL_CYAN);
      c.drawFastHLine(rx0, ry1, 10, COL_CYAN);
      c.drawFastVLine(rx0, ry1 - 9, 10, COL_CYAN);
      c.drawFastHLine(rx1 - 9, ry1, 10, COL_CYAN);
      c.drawFastVLine(rx1, ry1 - 9, 10, COL_CYAN);

      // Etiqueta sutil centrada sobre la miniatura
      if (bandY <= 72 && (bandY + BAND_H) >= 58) {
        c.setTextSize(1);
        c.setTextColor(COL_CYAN);
        c.setCursor(87, 63 - bandY);
        c.print("CAM B/W 1:1");
      }

      // Pequeña mira central sutil dentro de la miniatura
      c.drawFastHLine(CX - 10, retY - bandY, 6, COL_YELLOW);
      c.drawFastHLine(CX + 5, retY - bandY, 6, COL_YELLOW);
      c.drawFastVLine(CX, retY - bandY - 6, 4, COL_YELLOW);
      c.drawFastVLine(CX, retY - bandY + 3, 4, COL_YELLOW);
    }

    c.drawCircle(CX, CY - bandY, 118, COL_RING);

    if (bandY == 0) {
      char povTag[6];
      if (g_cam.isPfdOnly || g_cam.pov == 15) strcpy(povTag, "PFD");
      else if (g_cam.pov == 0) strcpy(povTag, "ORB");
      else if (g_cam.pov == 1) strcpy(povTag, "COL");
      else if (g_cam.pov == 2) strcpy(povTag, "CAB");
      else snprintf(povTag, sizeof(povTag), "C%d", g_cam.pov - 2);

      c.fillRect(36, 14, 168, 24, COL_BG);
      c.drawRect(36, 14, 168, 24, COL_RING);
      c.setTextSize(1);
      c.setTextColor(COL_GREEN);
      c.setCursor(44, 18);
      if (g_cam.plyIdx == 0) {
        if (g_cam.plyTotal <= 1) c.printf("%-3s  MIO      HDG%03d", povTag, g_cam.hdg);
        else c.printf("%-3s  MIO %d/%d  HDG%03d", povTag, 1, g_cam.plyTotal, g_cam.hdg);
      } else {
        c.printf("%-3s  JUG %d/%d  HDG%03d", povTag, g_cam.plyIdx + 1, g_cam.plyTotal, g_cam.hdg);
      }
      c.setTextColor(COL_CYAN);
      c.setCursor(44, 28);
      c.printf("%.22s", g_cam.name);
    }

    if (bandY <= 216 && (bandY + BAND_H) >= 184) {
      c.fillRect(42, 186 - bandY, 156, 26, COL_BG);
      c.drawRect(42, 186 - bandY, 156, 26, COL_RING);
      c.setTextSize(1);
      c.setTextColor(COL_TEXT);
      c.setCursor(48, 190 - bandY);
      c.printf("%4dkm/h  %5dm", g_cam.spdKmh, g_cam.altM);
      c.setTextColor(COL_YELLOW);
      c.setCursor(48, 201 - bandY);
      if (g_cam.distM >= 1000) c.printf("DIST %.1fkm  P%+d", g_cam.distM / 1000.0f, (int)roundf(g_cam.pitch));
      else c.printf("DIST %4dm   P%+d", g_cam.distM, (int)roundf(g_cam.pitch));
    }

    tft.drawRGBBitmap(0, bandY, buf, SCR_W, BAND_H);
  }
  g_lastFullScreenMode = SCR_CAM;
  g_lastCamSubMode = g_cam.isPfdOnly ? 1 : 0;
  g_lastCamChromeMs = millis();
}

static void renderModeOnActiveTft(int mode) {
  if (mode != SCR_CAM) {
    g_lastFullScreenMode = mode;
    g_lastCamSubMode = -1;
  }
  if (mode == SCR_PFD) renderPfdScreen();
  else if (mode == SCR_RADAR) renderMapOrRadar(true);
  else if (mode == SCR_RADAR_AG) renderMapOrRadar(true, RF_AG);
  else if (mode == SCR_GAUGE) renderGaugeScreen();
  else if (mode == SCR_RUNWAY) renderRunwayScreen();
  else if (mode == SCR_CAM) renderCamScreen();
  else renderMapOrRadar(false);
}

static void renderCurrentScreen() {
  if (!g_band) return;
  if (g_tft2CsPin > 0) digitalWrite(g_tft2CsPin, HIGH);
  digitalWrite(TFT_CS, HIGH);
  g_activeTft = &tft1;
  renderModeOnActiveTft(g_screenMode);
  digitalWrite(TFT_CS, HIGH);
  if (g_tft2Enabled && tft2 != nullptr) {
    g_lastFullScreenMode = -1;
    g_activeTft = tft2;
    renderModeOnActiveTft(g_screenMode2);
    if (g_tft2CsPin > 0) digitalWrite(g_tft2CsPin, HIGH);
    g_lastFullScreenMode = -1;
    g_activeTft = &tft1;
  }
}

static void handleBootButton() {
  bool cur = digitalRead(BTN_MODE);
  unsigned long now = millis();

  if (g_btnLast == HIGH && cur == LOW) {
    g_btnDownMs = now;
    g_btnLongHandled = false;
  } else if (cur == LOW && !g_btnLongHandled && (now - g_btnDownMs) > 600) {
    if (g_screenMode == SCR_RUNWAY) {
      g_rwyManualIdx = -1; // Largo en Pista -> volver a AUTO más cercana
    } else if (g_screenMode == SCR_CAM) {
      HOST_SERIAL.println("CAMBTN:POV");
    } else if (g_screenMode == SCR_RADAR || g_screenMode == SCR_RADAR_AG) {
      g_radarFilter = (g_radarFilter + 1) % 3; // Largo en Radar -> ALL / A-A / A-G
      if (g_radarFilter == RF_AG) g_screenMode = SCR_RADAR_AG;
      else g_screenMode = SCR_RADAR;
    } else {
      g_headingUp = !g_headingUp;
    }
    g_pendingSingleClick = false;
    g_btnLongHandled = true;
  } else if (g_btnLast == LOW && cur == HIGH) {
    if (!g_btnLongHandled && (now - g_btnDownMs) > 35) {
      if (g_pendingSingleClick && (now - g_lastClickUpMs) <= 350) {
        g_pendingSingleClick = false;
        if (g_screenMode == SCR_RUNWAY) {
          stepRunwaySelection(1);
        } else if (g_screenMode == SCR_CAM) {
          HOST_SERIAL.println("CAMBTN:NEXT");
        } else {
          g_zoomIdx = (g_zoomIdx + 1) % (sizeof(ZOOM_LEVELS) / sizeof(ZOOM_LEVELS[0]));
        }
      } else {
        g_pendingSingleClick = true;
        g_lastClickUpMs = now;
      }
    }
  }

  if (g_pendingSingleClick && (now - g_lastClickUpMs) > 350) {
    g_pendingSingleClick = false;
    g_screenMode = (g_screenMode + 1) % 7;
    if (g_screenMode == SCR_RADAR_AG) g_radarFilter = RF_AG;
    else if (g_screenMode == SCR_RADAR && g_radarFilter == RF_AG) g_radarFilter = RF_ALL;
  }
  g_btnLast = cur;
}

void setup() {
  HOST_SERIAL.setRxBufferSize(16384);
  HOST_SERIAL.setTimeout(20);
#if ESP32_USE_TINYUSB_HID
  HOST_SERIAL.setTxTimeoutMs(20);
  HOST_SERIAL.begin(115200);
  g_gamepad.begin();
  USB.productName("Botonera 3.0 TFT");
  USB.manufacturerName("SP2_CockpitMaker");
  USB.begin();
#else
  HOST_SERIAL.begin(115200);
#endif
  pinMode(BTN_MODE, INPUT_PULLUP);

  if (TFT_BLK >= 0) {
    pinMode(TFT_BLK, OUTPUT);
    digitalWrite(TFT_BLK, HIGH);
  }

  reclaimSpiAndCsPins();
  tft1.begin(40000000);
  reclaimSpiAndCsPins();
  tft1.setRotation(0);
  tft1.fillScreen(COL_BG);
  digitalWrite(TFT_CS, HIGH);
  if (TFT2_SCK_DEFAULT > 0 && TFT2_MOSI_DEFAULT > 0) {
    ensureTft2(TFT2_SCK_DEFAULT, TFT2_MOSI_DEFAULT, TFT2_CS_DEFAULT);
  }

  g_band = new GFXcanvas16(SCR_W, BAND_H);
  if (!g_band || !g_band->getBuffer()) {
    tft.setTextColor(COL_RED);
    tft.setTextSize(2);
    tft.setCursor(25, 110);
    tft.print("ERR RAM BAND");
    while (true) delay(1000);
  }

  for (int i = 0; i < 256; i++) {
    g_gray565[i] = ((uint16_t)(i & 0xF8) << 8) | ((uint16_t)(i & 0xFC) << 3) | (i >> 3);
  }
  g_camBuf = (uint8_t*)malloc(CAM_FRAME_BYTES + 2);
  g_camRxBuf = (uint8_t*)malloc(CAM_FRAME_BYTES + 2);

  initAuxIo();
  renderCurrentScreen();
}

static char g_lineBuf[512];
static int g_lineLen = 0;
static unsigned long g_lastRenderMs = 0;

void loop() {
  handleBootButton();
  pollAuxButtons();

  if (g_camRxRemaining > 0 && (millis() - g_camRxStartMs) > 350UL) {
    g_camRxRemaining = 0;
  }

  bool dirty = false;
  while (HOST_SERIAL.available() > 0) {
    if (g_camRxRemaining > 0 && g_camRxBuf != nullptr) {
      int avail = HOST_SERIAL.available();
      int chunk = min(avail, g_camRxRemaining);
      size_t got = HOST_SERIAL.readBytes(g_camRxBuf + g_camRxOffset, chunk);
      g_camRxOffset += (int)got;
      g_camRxRemaining -= (int)got;
      if (g_camRxRemaining <= 0) {
        g_camRxRemaining = 0;
        if (g_camBuf != nullptr && g_camRxBuf[CAM_FRAME_BYTES] == 0x55 && g_camRxBuf[CAM_FRAME_BYTES + 1] == 0xAA) {
          memcpy(g_camBuf, g_camRxBuf, CAM_FRAME_BYTES);
          g_cam.isPfdOnly = false;
          g_cam.isMapOnly = false;
          g_cam.hasFrame = true;
          g_cam.lastRxMs = millis();
          dirty = true;
        }
        break;
      }
      continue;
    }

    char ch = (char)HOST_SERIAL.read();
    if (ch == '\n' || ch == '\r') {
      if (g_lineLen > 0) {
        g_lineBuf[g_lineLen] = '\0';
        if (parseNavLine(g_lineBuf) || parseContactsLine(g_lineBuf) || parseScreenCmdLine(g_lineBuf) || parseCamLine(g_lineBuf)) {
          dirty = true;
        } else {
          parseAuxLine(g_lineBuf);
        }
        g_lineLen = 0;
      }
    } else if (g_lineLen < (int)sizeof(g_lineBuf) - 1) {
      g_lineBuf[g_lineLen++] = ch;
    }
  }

  unsigned long now = millis();
  if (g_camRxRemaining == 0 && (dirty || (now - g_lastRenderMs) >= 120)) {
    g_lastRenderMs = now;
    renderCurrentScreen();
  }
}

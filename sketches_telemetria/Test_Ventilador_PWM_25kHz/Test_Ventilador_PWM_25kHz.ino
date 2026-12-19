// Test_Ventilador_PWM_25kHz.ino
// Prueba directa de ventilador PC PWM (4 hilos) en Arduino Pro Micro / Leonardo (Pin 9) SIN HW-095,
// controlada por potenciómetro en el pin analógico A0 (o por Monitor Serie).
//
// ADVERTENCIA DE SEGURIDAD:
//   - SOLO conectar directamente al Pin 9 el 4.º cable de señal PWM (normalmente AZUL) de un ventilador PC de 4 pines.
//   - El +12V (amarillo/rojo) y GND (negro) van DIRECTOS a la fuente de 12V.
//   - Unir el GND de la fuente 12V con el GND del Arduino Pro Micro (masa común obligatoria).
//   - NO conectar un ventilador de 2 o 3 cables directamente al Pin 9: quemaría el pin del Arduino.
//   - En Pro Micro, el pin analógico 0 es A0 (el pin digital 0 / RX no es analógico).

#include <Arduino.h>

const int FAN_PWM_PIN = 9;  // OC1A en ATmega32U4 (Pro Micro / Leonardo)
const int POT_PIN     = A0; // Pin analógico 0 (potenciómetro: VCC, A0, GND)

struct RampStep {
  int pct;
  unsigned long durationMs;
};

const RampStep RAMP_STEPS[] = {
  {   0, 3000UL },
  {  25, 4000UL },
  {  50, 4000UL },
  {  75, 4000UL },
  { 100, 8000UL }
};
const int NUM_STEPS = sizeof(RAMP_STEPS) / sizeof(RAMP_STEPS[0]);

enum ControlMode {
  MODE_POT,
  MODE_AUTO,
  MODE_MANUAL
};

ControlMode mode = MODE_POT;
int currentStep = 0;
int currentPercent = -1;
int lastPotRaw = -1;
unsigned long stepStartedAt = 0;
unsigned long lastPotReadAt = 0;

char rxBuf[48];
uint8_t rxPos = 0;

void setupFanPwm25kHz() {
  pinMode(FAN_PWM_PIN, OUTPUT);
  digitalWrite(FAN_PWM_PIN, LOW);

#if defined(__AVR_ATmega32U4__)
  // Timer1: Fast PWM Modo 14 (TOP = ICR1), Prescaler /1 -> 16 MHz / 640 = 25,000 Hz exactos
  TCCR1A = 0;
  TCCR1B = 0;
  TCNT1 = 0;
  ICR1 = 640;
  OCR1A = 0;
  TCCR1A = (1 << WGM11);
  TCCR1B = (1 << WGM13) | (1 << WGM12) | (1 << CS10);
#endif
}

void setFanPercent(int pct, bool logPwm = true) {
  pct = constrain(pct, 0, 100);
  currentPercent = pct;

#if defined(__AVR_ATmega32U4__)
  if (pct == 0) {
    TCCR1A &= ~(1 << COM1A1);
    digitalWrite(FAN_PWM_PIN, LOW);
  } else if (pct == 100) {
    TCCR1A &= ~(1 << COM1A1);
    digitalWrite(FAN_PWM_PIN, HIGH);
  } else {
    OCR1A = (uint16_t)(((unsigned long)pct * 640UL) / 100UL);
    TCCR1A |= (1 << COM1A1);
  }
#else
  if (pct == 0) {
    analogWrite(FAN_PWM_PIN, 0);
  } else if (pct == 100) {
    analogWrite(FAN_PWM_PIN, 255);
  } else {
    analogWrite(FAN_PWM_PIN, map(pct, 0, 100, 0, 255));
  }
#endif

  if (logPwm) {
    Serial.print(F("[PWM] Velocidad fijada a: "));
    Serial.print(pct);
    Serial.println(F("%"));
  }
}

int readPotAverage() {
  long sum = 0;
  for (int i = 0; i < 8; i++) {
    sum += analogRead(POT_PIN);
  }
  return (int)(sum / 8);
}

void updateFromPot(bool force) {
  int raw = readPotAverage();
  int pct;
  if (raw <= 15) {
    pct = 0;
  } else if (raw >= 1008) {
    pct = 100;
  } else {
    pct = (int)map(raw, 15, 1008, 0, 100);
  }

  if (force || (pct != currentPercent && (lastPotRaw < 0 || abs(raw - lastPotRaw) >= 6 || pct == 0 || pct == 100))) {
    lastPotRaw = raw;
    setFanPercent(pct, false);
    Serial.print(F("[POT] ADC="));
    Serial.print(raw);
    Serial.print(F(" -> "));
    Serial.print(pct);
    Serial.println(F("%"));
  }
}

void printHelp() {
  Serial.println(F("=== Comandos disponibles (115200 baud) ==="));
  Serial.println(F("  POT    -> Control por potenciometro en A0 (por defecto)"));
  Serial.println(F("  0..100 -> Fijar porcentaje PWM exacto (modo manual)"));
  Serial.println(F("  MAX    -> Fijar 100% velocidad maxima"));
  Serial.println(F("  STOP   -> Fijar 0% (parar)"));
  Serial.println(F("  AUTO   -> Rampa automatica (0->25->50->75->100%)"));
  Serial.println(F("  HELP/? -> Mostrar esta ayuda"));
}

void startPotMode() {
  mode = MODE_POT;
  lastPotRaw = -1;
  lastPotReadAt = millis();
  Serial.println(F("[MODO] Potenciometro (A0) activado"));
  updateFromPot(true);
}

void startAutoRamp() {
  mode = MODE_AUTO;
  currentStep = 0;
  stepStartedAt = millis();
  Serial.println(F("[MODO] Rampa automatica iniciada: 0% -> 25% -> 50% -> 75% -> 100%"));
  setFanPercent(RAMP_STEPS[currentStep].pct);
}

void handleCommand(String cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  String upper = cmd;
  upper.toUpperCase();

  if (upper == "HELP" || upper == "?") {
    printHelp();
    return;
  }

  if (upper == "POT") {
    startPotMode();
    return;
  }

  if (upper == "AUTO") {
    startAutoRamp();
    return;
  }

  if (upper == "MAX") {
    mode = MODE_MANUAL;
    Serial.println(F("[MODO] Manual -> MAX"));
    setFanPercent(100);
    return;
  }

  if (upper == "STOP") {
    mode = MODE_MANUAL;
    Serial.println(F("[MODO] Manual -> STOP"));
    setFanPercent(0);
    return;
  }

  bool isNumber = true;
  for (unsigned int i = 0; i < cmd.length(); i++) {
    if (!isDigit(cmd[i])) {
      isNumber = false;
      break;
    }
  }

  if (isNumber) {
    int pct = constrain(cmd.toInt(), 0, 100);
    mode = MODE_MANUAL;
    Serial.println(F("[MODO] Manual"));
    setFanPercent(pct);
  } else {
    Serial.print(F("[WARN] Comando no reconocido: "));
    Serial.println(cmd);
    printHelp();
  }
}

void setup() {
  Serial.begin(115200);
  setupFanPwm25kHz();

  unsigned long t0 = millis();
  while (!Serial && (millis() - t0 < 1500UL)) {
    // Espera breve opcional para Monitor Serie en USB nativo (Pro Micro)
  }

  Serial.println(F("=== Test Ventilador PC PWM 25 kHz (Pin 9 + Potenciometro A0, sin HW-095) ==="));
  printHelp();
  startPotMode();
}

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      rxBuf[rxPos] = '\0';
      handleCommand(String(rxBuf));
      rxPos = 0;
    } else if (c != '\r' && rxPos < sizeof(rxBuf) - 1) {
      rxBuf[rxPos++] = c;
    }
  }

  unsigned long now = millis();
  if (mode == MODE_POT) {
    if (now - lastPotReadAt >= 30UL) {
      lastPotReadAt = now;
      updateFromPot(false);
    }
  } else if (mode == MODE_AUTO) {
    if (now - stepStartedAt >= RAMP_STEPS[currentStep].durationMs) {
      currentStep = (currentStep + 1) % NUM_STEPS;
      stepStartedAt = now;
      setFanPercent(RAMP_STEPS[currentStep].pct);
    }
  }
}

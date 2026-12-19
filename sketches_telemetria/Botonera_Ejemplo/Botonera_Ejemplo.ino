// Botonera_Ejemplo.ino – Botonera bidireccional para App-Telemetry-SP2
// - Al pulsar un botón físico, envía "BTN:1\n", "BTN:2\n", etc. al PC.
// - La app pulsa la tecla asignada en el juego (ej. G, B, 1, 2).
// - El juego envía su estado real por telemetría y la app responde "B1=1;B2=0;..."
//   encendiendo o apagando los LEDs de la botonera.

const uint8_t BTN_PINS[4] = { 2, 3, 4, 5 };     // Botones conectados a GND (INPUT_PULLUP)
const uint8_t LED_PINS[4] = { 6, 7, 8, 9 };     // LEDs de cada botón (con resistencia 220 ohm)

bool lastState[4] = { HIGH, HIGH, HIGH, HIGH };
unsigned long lastDebounce[4] = { 0, 0, 0, 0 };

void setup() {
  Serial.begin(115200);
  for (int i = 0; i < 4; i++) {
    pinMode(BTN_PINS[i], INPUT_PULLUP);
    pinMode(LED_PINS[i], OUTPUT);
    digitalWrite(LED_PINS[i], LOW);
  }
}

void loop() {
  // 1. Leer botones físicos y enviar BTN:<n>
  for (int i = 0; i < 4; i++) {
    bool reading = digitalRead(BTN_PINS[i]);
    if (reading == LOW && lastState[i] == HIGH && (millis() - lastDebounce[i]) > 180) {
      lastDebounce[i] = millis();
      Serial.print("BTN:");
      Serial.println(i + 1);
    }
    lastState[i] = reading;
  }

  // 2. Leer estados B1..B4 enviados desde App-Telemetry-SP2
  if (Serial.available()) {
    String line = Serial.readStringUntil('\n');
    line.trim();
    int start = 0;
    while (start < (int)line.length()) {
      int sep = line.indexOf(';', start);
      if (sep == -1) sep = line.length();
      String pair = line.substring(start, sep);
      int eq = pair.indexOf('=');
      if (eq > 0 && pair.charAt(0) == 'B') {
        int idx = pair.substring(1, eq).toInt() - 1;
        int val = pair.substring(eq + 1).toInt();
        if (idx >= 0 && idx < 4) {
          digitalWrite(LED_PINS[idx], val > 0 ? HIGH : LOW);
        }
      }
      start = sep + 1;
    }
  }
}

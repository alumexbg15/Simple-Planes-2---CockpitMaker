// TFT_Redonda_128.ino – Pantalla TFT Redonda 1.28" (GC9A01 240x240)
// Requiere librerías: Adafruit_GFX y Adafruit_GC9A01A (Gestor de Librerías Arduino IDE)
// Lee canal "T1=<valor>;" desde App-Telemetry-SP2 y muestra un indicador circular.

#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_GC9A01A.h>

#define TFT_CS   10
#define TFT_DC   8
#define TFT_RST  9

Adafruit_GC9A01A tft(TFT_CS, TFT_DC, TFT_RST);
long lastVal = -999999L;

void drawGauge(long val) {
  tft.fillCircle(120, 120, 85, GC9A01A_BLACK);
  tft.drawCircle(120, 120, 115, GC9A01A_CYAN);
  tft.setTextColor(GC9A01A_WHITE);
  tft.setTextSize(4);
  String s = String(val);
  int16_t x1, y1; uint16_t w, h;
  tft.getTextBounds(s, 0, 0, &x1, &y1, &w, &h);
  tft.setCursor(120 - w / 2, 120 - h / 2);
  tft.print(s);
}

void setup() {
  Serial.begin(115200);
  tft.begin();
  tft.setRotation(0);
  tft.fillScreen(GC9A01A_BLACK);
  drawGauge(0);
}

void loop() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim();
  int start = 0;
  while (start < (int)line.length()) {
    int sep = line.indexOf(';', start);
    if (sep == -1) sep = line.length();
    String pair = line.substring(start, sep);
    int eq = pair.indexOf('=');
    if (eq > 0 && pair.substring(0, eq) == "T1") {
      long val = pair.substring(eq + 1).toInt();
      if (val != lastVal) {
        drawGauge(val);
        lastVal = val;
      }
    }
    start = sep + 1;
  }
}

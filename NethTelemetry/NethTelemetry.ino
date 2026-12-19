// NethTelemetry.ino – Arduino Pro Micro telemetry visualizer
// WS2812 strip (15 LEDs) on pin 15
// Servo on pin 9 (maps PitchAngle -45..+45 -> 0..180)

#include <Adafruit_NeoPixel.h>
#include <Servo.h>

#define LED_PIN      15   // WS2812 data pin (digital 15)
#define LED_COUNT    15
#define SERVO_PIN    9    // Servo PWM pin

Adafruit_NeoPixel strip(LED_COUNT, LED_PIN, NEO_GRB + NEO_KHZ800);
Servo pitchServo;

// State to avoid unnecessary strip.show()
uint8_t currentLedsOn = 255; // impossible initial value

void setup() {
  Serial.begin(115200);
  while (!Serial) { ; } // wait for serial ready (optional)
  strip.begin();
  strip.show(); // all off
  pitchServo.attach(SERVO_PIN);
  pitchServo.write(90); // centre
}

void loop() {
  if (Serial.available()) {
    String line = Serial.readStringUntil('\n');
    line.trim();
    if (line.length() == 0) return;
    int comma = line.indexOf(',');
    if (comma == -1) return;
    int leds = line.substring(0, comma).toInt();
    int angle = line.substring(comma + 1).toInt();
    // Clamp values
    leds = constrain(leds, 0, LED_COUNT);
    angle = constrain(angle, 0, 180);
    // Update LEDs only if count changed
    if (leds != currentLedsOn) {
      for (uint8_t i = 0; i < LED_COUNT; i++) {
        if (i < leds) {
          // Green colour, you can change to any RGB
          strip.setPixelColor(i, strip.Color(0, 150, 0));
        } else {
          strip.setPixelColor(i, 0); // off
        }
      }
      strip.show();
      currentLedsOn = leds;
    }
    // Update servo position
    pitchServo.write(angle);
  }
}

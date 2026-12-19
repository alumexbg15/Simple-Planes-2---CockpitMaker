// NethTelemetry.ino – Arduino Nano Telemetry Visualizer (Pines configurables desde la App)
// Acepta:
//   - Configuración de pines: "CFG:L1=15;S1=9;M1=10;B1=7;D1=3,4;D2=5,6;\n"
//   - Datos KV:               "L1=4;S1=90;M1=200;D1=320;D2=415;B1=1;\n"
//   - Datos CSV:              "4,90,320,415\n"

#include <Adafruit_NeoPixel.h>
#include <Servo.h>

#define LED_COUNT     15
#define TM1637_6D_SWAP true

int pinLedStrip = 15; // A1 en Nano
int pinServo    = 9;
int pinMotorEna[4] = {10, -1, -1, -1};
int pinMotorIn1[4] = {-1, -1, -1, -1};
int pinMotorIn2[4] = {-1, -1, -1, -1};
int pinBtnLed1  = 7;
int disp1Dio    = 3, disp1Clk = 4;
int disp2Dio    = 5, disp2Clk = 6;

Adafruit_NeoPixel strip(LED_COUNT, 15, NEO_GRB + NEO_KHZ800);
Servo pitchServo;

const uint8_t SEG_DIGITS[] = { 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F };
const uint8_t SEG_MINUS = 0x40;
const uint8_t SEG_BLANK = 0x00;

class TM1637_6D {
  uint8_t _clk, _dio;
  void bitDelay() { delayMicroseconds(15); }
  void start() {
    pinMode(_dio, OUTPUT); digitalWrite(_clk, HIGH); digitalWrite(_dio, HIGH);
    bitDelay(); digitalWrite(_dio, LOW); bitDelay(); digitalWrite(_clk, LOW);
  }
  void stop() {
    pinMode(_dio, OUTPUT); digitalWrite(_clk, LOW); digitalWrite(_dio, LOW);
    bitDelay(); digitalWrite(_clk, HIGH); bitDelay(); digitalWrite(_dio, HIGH); bitDelay();
  }
  void writeByte(uint8_t b) {
    pinMode(_dio, OUTPUT);
    for (uint8_t i = 0; i < 8; i++) {
      digitalWrite(_clk, LOW); bitDelay();
      digitalWrite(_dio, (b & 0x01) ? HIGH : LOW); bitDelay();
      digitalWrite(_clk, HIGH); bitDelay();
      b >>= 1;
    }
    digitalWrite(_clk, LOW); pinMode(_dio, INPUT_PULLUP); bitDelay();
    digitalWrite(_clk, HIGH); bitDelay(); digitalWrite(_clk, LOW); pinMode(_dio, OUTPUT);
  }
public:
  TM1637_6D(uint8_t clk, uint8_t dio) : _clk(clk), _dio(dio) {}
  void setPins(uint8_t dio, uint8_t clk) {
    _dio = dio; _clk = clk;
    begin(5);
  }
  void begin(uint8_t brightness = 5) {
    pinMode(_clk, OUTPUT); pinMode(_dio, OUTPUT);
    digitalWrite(_clk, HIGH); digitalWrite(_dio, HIGH);
    start(); writeByte(0x88 | (brightness & 0x07)); stop();
    showNumber(0);
  }
  void showNumber(long val) {
    uint8_t buf[6] = { SEG_BLANK, SEG_BLANK, SEG_BLANK, SEG_BLANK, SEG_BLANK, SEG_BLANK };
    bool neg = val < 0;
    if (neg) val = -val;
    if (val > 999999L) val = 999999L;
    if (val == 0) {
      buf[5] = SEG_DIGITS[0];
    } else {
      int idx = 5;
      while (val > 0 && idx >= 0) { buf[idx--] = SEG_DIGITS[val % 10]; val /= 10; }
      if (neg && idx >= 0) buf[idx] = SEG_MINUS;
    }
    uint8_t out[6];
    if (TM1637_6D_SWAP) {
      out[0] = buf[2]; out[1] = buf[1]; out[2] = buf[0];
      out[3] = buf[5]; out[4] = buf[4]; out[5] = buf[3];
    } else {
      for (int i = 0; i < 6; i++) out[i] = buf[i];
    }
    start(); writeByte(0x40); stop();
    start(); writeByte(0xC0);
    for (int i = 0; i < 6; i++) writeByte(out[i]);
    stop();
  }
};

TM1637_6D disp1(disp1Clk, disp1Dio);
TM1637_6D disp2(disp2Clk, disp2Dio);

uint8_t currentLedsOn = 255;
int currentAngle = -1;
int currentPwm[4]  = {-1, -1, -1, -1};
long currentDisp1 = -9999999L;
long currentDisp2 = -9999999L;

void configMotor(int idx, int ena, int in1, int in2) {
  if (idx < 0 || idx >= 4) return;
  pinMotorEna[idx] = ena;
  pinMotorIn1[idx] = in1;
  pinMotorIn2[idx] = in2;
  if (ena >= 0) { pinMode(ena, OUTPUT); analogWrite(ena, 0); }
  if (in1 >= 0) { pinMode(in1, OUTPUT); digitalWrite(in1, LOW); }
  if (in2 >= 0) { pinMode(in2, OUTPUT); digitalWrite(in2, LOW); }
  currentPwm[idx] = -1;
}

void writeMotor(int idx, int pwm) {
  if (idx < 0 || idx >= 4) return;
  int ena = pinMotorEna[idx];
  if (ena < 0) return;
  pwm = constrain(pwm, 0, 255);
  if (pwm == currentPwm[idx]) return;
  bool wasRunning = (currentPwm[idx] > 0);
  bool nowRunning = (pwm > 0);
  bool firstSet = (currentPwm[idx] < 0);
  currentPwm[idx] = pwm;
  int in1 = pinMotorIn1[idx];
  int in2 = pinMotorIn2[idx];
  if (firstSet || wasRunning != nowRunning) {
    if (!nowRunning) {
      if (in1 >= 0) digitalWrite(in1, LOW);
      if (in2 >= 0) digitalWrite(in2, LOW);
    } else {
      if (in1 >= 0) digitalWrite(in1, HIGH);
      if (in2 >= 0) digitalWrite(in2, LOW);
    }
  }
  analogWrite(ena, nowRunning ? pwm : 0);
}

void applyPinConfig(const String& key, const String& val) {
  if (key == "L1") {
    int p = val.toInt();
    if (p > 0 && p != pinLedStrip) {
      pinLedStrip = p;
      strip.setPin(pinLedStrip);
      strip.begin();
      strip.show();
      currentLedsOn = 255;
    }
  } else if (key == "S1") {
    int p = val.toInt();
    if (p > 0 && p != pinServo) {
      pinServo = p;
      pitchServo.detach();
      pitchServo.attach(pinServo);
      currentAngle = -1;
    }
  } else if (key.length() == 2 && key[0] == 'M' && key[1] >= '1' && key[1] <= '4') {
    int idx = key[1] - '1';
    int c1 = val.indexOf(',');
    int ena = (c1 > 0) ? val.substring(0, c1).toInt() : val.toInt();
    int in1 = -1;
    int in2 = -1;
    if (c1 > 0) {
      int c2 = val.indexOf(',', c1 + 1);
      if (c2 > 0) {
        in1 = val.substring(c1 + 1, c2).toInt();
        in2 = val.substring(c2 + 1).toInt();
      } else {
        in1 = val.substring(c1 + 1).toInt();
      }
    }
    if (ena > 0) configMotor(idx, ena, in1, in2);
  } else if (key == "B1") {
    int p = val.toInt();
    if (p > 0) { pinBtnLed1 = p; pinMode(pinBtnLed1, OUTPUT); }
  } else if (key == "D1") {
    int comma = val.indexOf(',');
    if (comma > 0) {
      int dio = val.substring(0, comma).toInt();
      int clk = val.substring(comma + 1).toInt();
      if (dio > 0 && clk > 0) { disp1Dio = dio; disp1Clk = clk; disp1.setPins(dio, clk); currentDisp1 = -9999999L; }
    }
  } else if (key == "D2") {
    int comma = val.indexOf(',');
    if (comma > 0) {
      int dio = val.substring(0, comma).toInt();
      int clk = val.substring(comma + 1).toInt();
      if (dio > 0 && clk > 0) { disp2Dio = dio; disp2Clk = clk; disp2.setPins(dio, clk); currentDisp2 = -9999999L; }
    }
  }
}

void applyChannel(const String& key, long val) {
  if (key == "L1") {
    int leds = constrain((int)val, 0, LED_COUNT);
    if (leds != currentLedsOn) {
      for (uint8_t i = 0; i < LED_COUNT; i++)
        strip.setPixelColor(i, (i < leds) ? strip.Color(0, 150, 0) : 0);
      strip.show();
      currentLedsOn = leds;
    }
  } else if (key == "S1") {
    int angle = constrain((int)val, 0, 180);
    if (angle != currentAngle) { pitchServo.write(angle); currentAngle = angle; }
  } else if (key.length() == 2 && key[0] == 'M' && key[1] >= '1' && key[1] <= '4') {
    int idx = key[1] - '1';
    writeMotor(idx, (int)val);
  } else if (key == "D1") {
    if (val != currentDisp1) { disp1.showNumber(val); currentDisp1 = val; }
  } else if (key == "D2") {
    if (val != currentDisp2) { disp2.showNumber(val); currentDisp2 = val; }
  } else if (key == "B1") {
    digitalWrite(pinBtnLed1, val > 0 ? HIGH : LOW);
  }
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(10);
  strip.begin(); strip.show();
  pitchServo.attach(pinServo); pitchServo.write(90);
  for (int i = 0; i < 4; i++) {
    if (pinMotorEna[i] >= 0) configMotor(i, pinMotorEna[i], pinMotorIn1[i], pinMotorIn2[i]);
  }
  pinMode(pinBtnLed1, OUTPUT); digitalWrite(pinBtnLed1, LOW);
  disp1.begin(5);
  disp2.begin(5);
}

char rxBuf[96];
uint8_t rxPos = 0;

void processLine(String line) {
  line.trim();
  if (line.length() == 0) return;

  if (line.startsWith("CFG:")) {
    String rest = line.substring(4);
    int start = 0;
    while (start < (int)rest.length()) {
      int sep = rest.indexOf(';', start);
      if (sep == -1) sep = rest.length();
      String pair = rest.substring(start, sep);
      int eq = pair.indexOf('=');
      if (eq > 0) applyPinConfig(pair.substring(0, eq), pair.substring(eq + 1));
      start = sep + 1;
    }
    return;
  }

  if (line.indexOf('=') != -1) {
    int start = 0;
    while (start < (int)line.length()) {
      int sep = line.indexOf(';', start);
      if (sep == -1) sep = line.length();
      String pair = line.substring(start, sep);
      int eq = pair.indexOf('=');
      if (eq > 0) applyChannel(pair.substring(0, eq), pair.substring(eq + 1).toInt());
      start = sep + 1;
    }
  } else {
    int c1 = line.indexOf(',');
    if (c1 == -1) return;
    int c2 = line.indexOf(',', c1 + 1);
    int c3 = (c2 != -1) ? line.indexOf(',', c2 + 1) : -1;
    applyChannel("L1", line.substring(0, c1).toInt());
    applyChannel("S1", (c2 != -1) ? line.substring(c1 + 1, c2).toInt() : line.substring(c1 + 1).toInt());
    if (c2 != -1) applyChannel("D1", (c3 != -1) ? line.substring(c2 + 1, c3).toInt() : line.substring(c2 + 1).toInt());
    if (c3 != -1) applyChannel("D2", line.substring(c3 + 1).toInt());
  }
}

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      rxBuf[rxPos] = '\0';
      processLine(String(rxBuf));
      rxPos = 0;
    } else if (c != '\r' && rxPos < sizeof(rxBuf) - 1) {
      rxBuf[rxPos++] = c;
    }
  }
}

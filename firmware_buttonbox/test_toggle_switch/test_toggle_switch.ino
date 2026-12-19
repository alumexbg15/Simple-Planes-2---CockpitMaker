/*
  =============================================================================
  TEST RÁPIDO: INTERRUPTOR DE PALANCA CON LED PARA ARDUINO LEONARDO
  =============================================================================
  Conexión física del interruptor:
    1. Terminal Plateado (+)      -> Pin 5V del Arduino Leonardo
    2. Terminal Dorado (⏚)        -> Pin GND del Arduino Leonardo
    3. Terminal Central (Acc/Load)-> Pin Digital 7 del Arduino Leonardo
                                     (con resistencia opcional 10k a GND)

  Funcionamiento:
    - Al subir la palanca a ON:
        * El LED azul del propio interruptor se enciende solo.
        * El Arduino lee HIGH (1).
        * El LED interno del Leonardo (Pin 13) se enciende.
        * Envía por el Monitor Serie: ">> INTERRUPTOR: [ON] (Activo)"
    - Al bajar la palanca a OFF:
        * El LED del interruptor se apaga.
        * El Arduino lee LOW (0).
        * El LED del Leonardo se apaga.
        * Envía por el Monitor Serie: ">> INTERRUPTOR: [OFF] (Reposo)"
  =============================================================================
*/

const int PIN_SWITCH = 7;      // Pin donde conectas el terminal central del interruptor
const int PIN_LED_PLACA = 13;  // LED integrado en la placa Arduino Leonardo

int ultimoEstado = -1;

void setup() {
  Serial.begin(115200);
  pinMode(PIN_SWITCH, INPUT);
  pinMode(PIN_LED_PLACA, OUTPUT);

  // Esperar a que el puerto serie USB se abra (opcional, máx 2 segundos)
  unsigned long start = millis();
  while (!Serial && (millis() - start < 2000));

  Serial.println("=================================================");
  Serial.println("  TEST DE INTERRUPTOR DE PALANCA CON LED (LEONARDO)");
  Serial.println("=================================================");
  Serial.println("Mueve la palanca para ver el cambio de estado...\n");
}

void loop() {
  int estadoActual = digitalRead(PIN_SWITCH);

  // Solo imprimimos si el estado cambia (para no inundar el monitor serie)
  if (estadoActual != ultimoEstado) {
    ultimoEstado = estadoActual;

    if (estadoActual == HIGH) {
      digitalWrite(PIN_LED_PLACA, HIGH);
      Serial.println(">> [ON]  INTERRUPTOR ACTIVADO  ➔ LED azul encendido (Señal HIGH)");
    } else {
      digitalWrite(PIN_LED_PLACA, LOW);
      Serial.println(">> [OFF] INTERRUPTOR APAGADO   ➔ LED azul apagado   (Señal LOW)");
    }
  }

  delay(20); // Pequeño retardo antirrebote (debounce)
}

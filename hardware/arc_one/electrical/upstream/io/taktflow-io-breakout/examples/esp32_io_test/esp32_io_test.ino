// TaktFlow I/O breakout: bench test for an ESP32 DevKit.
// Wiring (breakout J8 -> ESP32): GND-GND, 3V3-3V3, DI1-25, DI2-26, DI3-27, DI4-14,
// CT1-34, CT2-35 (ADC1 pins), TX-17, RX-16, DE-4.
// Prints the four inputs (1 = 24 V present), both clamp currents, and reads one Modbus holding register.

const int DI_PINS[4] = {25, 26, 27, 14};
const int CT_PINS[2] = {34, 35};
const int RS485_TX = 17, RS485_RX = 16, RS485_DE = 4;

const float CT_RATIO = 2000.0;   // 100 A : 50 mA clamp
const float BURDEN = 33.0;       // ohms on the breakout

const uint8_t MODBUS_ID = 1;     // device address to poll
const uint16_t MODBUS_REG = 0;   // holding register to read

float clampAmpsRms(int pin) {
  // 2000 samples at about 10 kHz covers 10 cycles at 50 Hz or 12 at 60 Hz
  const int N = 2000;
  double sum = 0, sumSq = 0;
  for (int i = 0; i < N; i++) {
    double v = analogReadMilliVolts(pin) / 1000.0;
    sum += v;
    sumSq += v * v;
    delayMicroseconds(100);
  }
  double mean = sum / N;                       // the 1.65 V bias, measured rather than assumed
  double vrms = sqrt(max(0.0, sumSq / N - mean * mean));
  return vrms / BURDEN * CT_RATIO;
}

uint16_t crc16(const uint8_t *b, int n) {
  uint16_t crc = 0xFFFF;
  for (int i = 0; i < n; i++) {
    crc ^= b[i];
    for (int k = 0; k < 8; k++) crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : crc >> 1;
  }
  return crc;
}

bool modbusRead(uint8_t id, uint16_t reg, uint16_t &value) {
  uint8_t q[8] = {id, 3, uint8_t(reg >> 8), uint8_t(reg), 0, 1};
  uint16_t c = crc16(q, 6);
  q[6] = c & 0xFF;
  q[7] = c >> 8;
  while (Serial2.available()) Serial2.read();
  digitalWrite(RS485_DE, HIGH);
  Serial2.write(q, 8);
  Serial2.flush();                 // wait for the last stop bit before releasing the bus
  digitalWrite(RS485_DE, LOW);
  uint8_t r[7];
  if (Serial2.readBytes(r, 7) != 7) return false;
  if (r[0] != id || r[1] != 3 || crc16(r, 5) != (r[5] | (r[6] << 8))) return false;
  value = (r[3] << 8) | r[4];
  return true;
}

void setup() {
  Serial.begin(115200);
  for (int p : DI_PINS) pinMode(p, INPUT);      // the breakout has its own 10k pull-ups
  analogSetAttenuation(ADC_11db);               // 0 to about 3.1 V range
  pinMode(RS485_DE, OUTPUT);
  digitalWrite(RS485_DE, LOW);
  Serial2.begin(9600, SERIAL_8N1, RS485_RX, RS485_TX);
  Serial2.setTimeout(200);
}

void loop() {
  Serial.print("DI ");
  for (int p : DI_PINS) Serial.print(digitalRead(p) == LOW ? '1' : '0');   // low = input on
  Serial.printf("   CT1 %.1f A   CT2 %.1f A", clampAmpsRms(CT_PINS[0]), clampAmpsRms(CT_PINS[1]));
  uint16_t v;
  if (modbusRead(MODBUS_ID, MODBUS_REG, v)) Serial.printf("   Modbus %u:%u = %u\n", MODBUS_ID, MODBUS_REG, v);
  else Serial.println("   Modbus: no reply");
  delay(1000);
}

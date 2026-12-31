// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 OpenWeld contributors
//
// ino_smoke.cpp - compile the real sketch against test/stub/Arduino.h and run
// setup() + loop() on the PC. Checks the glue that the core tests cannot see:
// safe output initialisation, pin polarity, ADC scaling, serial framing and
// the watchdog being fed.
#include <cstdio>
#include <iostream>

#include "../weld_supervisor.ino"

static int failures = 0, checks = 0;
#define EXPECT(c)                                                            \
  do {                                                                       \
    ++checks;                                                                \
    if (!(c)) { ++failures; std::cout << "  FAIL ino_smoke:" << __LINE__ << ": " #c "\n"; } \
  } while (0)

static void run(uint32_t ms) {
  for (uint32_t k = 0; k < ms; ++k) { ++stub::now_ms; loop(); }
}

static int code(double v_sensor) { return static_cast<int>(v_sensor * 0.6 / 3.3 * 4095.0 + 0.5); }

int main() {
  stub::reset();
  // Nothing wired: all opto inputs HIGH (= open/unsafe), ADC reads 0.
  setup();
  EXPECT(stub::output_before_mode_ok);  // LOW latched before OUTPUT enabled
  for (uint8_t p : kOutputs) EXPECT(stub::pin_mode[p] == OUTPUT && stub::pin_out[p] == LOW);
  for (uint8_t p : kInputs) EXPECT(stub::pin_mode[p] == INPUT_PULLUP);
  EXPECT(stub::wdt_ms == 100);
  run(30);
  EXPECT(stub::wdt_feeds == 30);
  EXPECT(stub::pin_out[pin::K1_DRV] == LOW && stub::pin_out[pin::K2_DRV] == LOW);
  EXPECT(stub::pin_out[pin::LAMP_RED] == HIGH);  // 24V_SAFE missing
  Serial.rx = "HELLO\r\nARM\nSENSE 1\n";
  run(1);
  EXPECT(Serial.tx.find("EV BOOT POR\n") != std::string::npos);
  EXPECT(Serial.tx.find("OK HELLO openweld-wis") != std::string::npos);
  EXPECT(Serial.tx.find("ERR ARM ESTOP\n") != std::string::npos);
  EXPECT(Serial.tx.find("ERR SENSE ESTOP\n") != std::string::npos);
  // Bare board: the K1/K2 feedback inputs float HIGH = "relay energised"
  // while commanded off. That is a relay-feedback mismatch, so 50 ms after
  // boot the supervisor latches INTERLOCK - the designed fail-safe.
  run(50);
  EXPECT(Serial.tx.find("EV FAULT INTERLOCK\n") != std::string::npos);

  // Wire a healthy cell: contacts closed (LOW), key LIVE, Hall at 0 A / 5 V,
  // relay feedback closed (released), touch opto dark (HIGH).
  for (uint8_t p : {pin::SAFE_FB, pin::KEY_LIVE, pin::DOOR, pin::GAS, pin::FUME, pin::K1_FB, pin::K2_FB})
    stub::pin_level[p] = LOW;
  for (uint8_t p : {pin::TRIP, pin::MOTION}) stub::pin_level[p] = LOW;
  EXPECT(stub::pin_out[pin::WELDER] == LOW);  // no welder mains without the safety relay
  stub::pin_level[pin::TOUCH_N] = HIGH;
  stub::adc_code[pin::ADC_HALL_5V] = code(5.0);
  stub::adc_code[pin::ADC_I] = code(2.5);
  stub::adc_code[pin::ADC_V] = code(0.6);  // 12.0 V
  run(5);
  Serial.tx.clear();
  Serial.rx = "RESET\nCFG welder_ready_ms 0\nARM\nSET 4800 6200\nTRIG 1\n";
  run(1);
  EXPECT(Serial.tx.find("OK RESET\nOK CFG welder_ready_ms 0\nOK ARM\nOK SET 4800 6200\nOK TRIG 1\n") != std::string::npos);
  EXPECT(stub::pin_out[pin::WELDER] == HIGH && stub::pin_out[pin::FAN] == HIGH);
  EXPECT(stub::pin_out[pin::UNLOCK] == LOW);
  EXPECT(stub::pwm_range == 10000 && stub::pwm[pin::PWM_FEED] == 4800 && stub::pwm[pin::PWM_VOLT] == 6200);
  EXPECT(stub::pin_out[pin::K1_DRV] == HIGH);
  EXPECT(stub::pin_out[pin::LAMP_BLUE] == HIGH);
  // The relay picks up: its NC aux opens (HIGH). 150 A at 3.75 mV/A = 2.5 + 0.5625 V.
  stub::pin_level[pin::K1_FB] = HIGH;
  stub::adc_code[pin::ADC_I] = code(2.5 + 0.5625);
  run(2);
  Serial.tx.clear();
  Serial.rx = "STATUS\n";
  run(1);
  EXPECT(Serial.tx.find("state=ARC") != std::string::npos);
  {
    const std::size_t at = Serial.tx.find("arc=1 i=");
    const int i = at == std::string::npos ? 0 : std::stoi(Serial.tx.substr(at + 8));
    EXPECT(i > 1490 && i < 1510);  // within 1 A
  }
  // Safety relay drops (E-stop): K1 off in the very next loop pass.
  stub::pin_level[pin::SAFE_FB] = HIGH;
  run(1);
  EXPECT(stub::pin_out[pin::K1_DRV] == LOW);
  EXPECT(Serial.tx.find("EV FAULT ESTOP") != std::string::npos);
  EXPECT(stub::pin_out[pin::WELDER] == LOW);
  EXPECT(stub::pwm[pin::PWM_FEED] == 0 && stub::pwm[pin::PWM_VOLT] == 0);
  // Host stops reading: lines are dropped, the loop never blocks.
  Serial.write_room = 0;
  Serial.rx = "STATUS\nSTATUS\n";
  run(1);
  EXPECT(tx_dropped == 2);
  EXPECT(stub::wdt_feeds > 80);

  std::cout << "ino_smoke: " << checks << " checks, " << failures << " failed\n";
  return failures == 0 ? 0 : 1;
}

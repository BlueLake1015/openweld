// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 OpenWeld contributors
//
// Minimal host stand-in for the arduino-pico API, just enough to compile
// weld_supervisor.ino on a PC and run setup()/loop() in test/ino_smoke.cpp.
// It is NOT an emulator: pins are plain arrays the test can poke.
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>

#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1
#define INPUT_PULLUP 2
#define LED_BUILTIN 25

namespace stub {
inline int pin_level[32];    // what digitalRead() returns (inputs)
inline int pin_out[32];      // last digitalWrite() value
inline int pin_mode[32];     // -1 = never configured
inline int pwm[32];          // analogWrite() value per GPIO
inline uint32_t pwm_range;
inline int adc_code[32];     // analogRead() value per GPIO (26..28)
inline uint32_t now_ms = 0;
inline uint32_t wdt_ms = 0, wdt_feeds = 0;
inline bool output_before_mode_ok = true;  // was LOW latched before OUTPUT?
inline void reset() {
  for (int i = 0; i < 32; ++i) { pin_level[i] = HIGH; pin_out[i] = -1; pin_mode[i] = -1; adc_code[i] = 0; }
  now_ms = 0; wdt_ms = 0; wdt_feeds = 0; output_before_mode_ok = true;
}
}  // namespace stub

inline void pinMode(uint8_t p, int mode) {
  if (mode == OUTPUT && stub::pin_out[p] != LOW) stub::output_before_mode_ok = false;
  stub::pin_mode[p] = mode;
}
inline void digitalWrite(uint8_t p, int v) { stub::pin_out[p] = v; }
inline int digitalRead(uint8_t p) { return stub::pin_level[p]; }
inline int analogRead(uint8_t p) { return stub::adc_code[p]; }
inline void analogReadResolution(int) {}
inline void analogWriteFreq(uint32_t) {}
inline void analogWriteRange(uint32_t r) { stub::pwm_range = r; }
inline void analogWrite(uint8_t p, int v) { stub::pwm[p] = v; }
inline uint32_t millis() { return stub::now_ms; }

struct StubSerial {
  std::string rx, tx;
  bool connected = true;
  int write_room = 256;
  void begin(unsigned long) {}
  explicit operator bool() const { return connected; }
  int available() const { return static_cast<int>(rx.size()); }
  int read() {
    if (rx.empty()) return -1;
    const int c = static_cast<unsigned char>(rx[0]);
    rx.erase(0, 1);
    return c;
  }
  int availableForWrite() const { return write_room; }
  size_t write(uint8_t c) { tx.push_back(static_cast<char>(c)); return 1; }
  size_t write(const uint8_t* b, size_t n) { tx.append(reinterpret_cast<const char*>(b), n); return n; }
};
inline StubSerial Serial;

struct StubRp2040 {
  void wdt_begin(uint32_t ms) { stub::wdt_ms = ms; }
  void wdt_reset() { ++stub::wdt_feeds; }
};
inline StubRp2040 rp2040;

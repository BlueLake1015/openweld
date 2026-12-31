// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 OpenWeld contributors
//
// weld_supervisor.ino - Arduino glue for the OpenWeld Weld I/O Supervisor.
//
// Board : Raspberry Pi Pico (RP2040)
// Core  : "Raspberry Pi Pico/RP2040" by Earle F. Philhower (arduino-pico)
// Build : Arduino IDE 2.x or arduino-cli, board "Raspberry Pi Pico",
//         USB stack "Pico SDK". The IDE compiles src/ automatically.
//
// This file contains NO safety decisions. It only:
//   1. forces every output OFF before anything else happens,
//   2. reads pins and the ADC and converts them to logical Inputs,
//   3. calls wis::Core (src/wis_core.*), which decides everything,
//   4. writes the Core's Outputs to the pins,
//   5. feeds the RP2040 hardware watchdog.
// If this loop ever stalls (bug, USB lock-up), the hardware watchdog resets
// the chip within 100 ms; during and after reset all GPIOs are inputs and the
// 100 k gate pull-downs hold every MOSFET - and therefore K1/K2 - OFF.
//
// Pin map: must match hardware/gantry/board/schematic.py (checked by tests/test_cabinet.py).

#include <hardware/watchdog.h>  // watchdog_caused_reboot() (Pico SDK)

#include "src/wis_analog.h"
#include "src/wis_core.h"

namespace pin {
// Opto-isolated 24 V inputs. The opto transistor pulls the pin LOW when its
// LED is lit, i.e. when the field contact is CLOSED / the signal is present.
// A broken wire or missing 24 V therefore reads HIGH = "open" = unsafe.
constexpr uint8_t SAFE_FB = 2;   // 24V_SAFE present (safety relay closed)
constexpr uint8_t KEY_LIVE = 3;  // key switch contact 2 closed = LIVE
constexpr uint8_t DOOR = 4;      // door switch closed
constexpr uint8_t GAS = 5;       // gas pressure switch closed
constexpr uint8_t FUME = 6;      // airflow switch closed = extraction works
constexpr uint8_t K1_FB = 7;     // K1 force-guided NC aux closed = released
constexpr uint8_t K2_FB = 8;     // K2 force-guided NC aux closed = released
constexpr uint8_t TOUCH_N = 9;   // touch opto: LOW = LED lit = NOT touching

// Low-side MOSFET drivers, active HIGH, 100 k pull-down on every gate.
constexpr uint8_t K1_DRV = 10;     // weld trigger relay coil
constexpr uint8_t K2_DRV = 11;     // touch-sense relay coil
constexpr uint8_t LAMP_GREEN = 12;
constexpr uint8_t LAMP_AMBER = 13;
constexpr uint8_t LAMP_BLUE = 14;
constexpr uint8_t LAMP_RED = 15;
constexpr uint8_t FAN = 16;        // fume fan contactor KM4
constexpr uint8_t UNLOCK = 17;     // return wire of the door lock coil
constexpr uint8_t TRIP = 18;       // input: torch coupling seated
constexpr uint8_t MOTION = 19;     // input: motion controller healthy
constexpr uint8_t PWM_FEED = 20;   // 0..10 V wire feed setting, isolated
constexpr uint8_t PWM_VOLT = 21;   // 0..10 V voltage setting, isolated
constexpr uint8_t WELDER = 22;     // return wire of the welder contactor KM3

// Analog (ADC0..2), each behind a 10k/15k divider and 100 nF.
constexpr uint8_t ADC_I = 26;        // Hall transducer output
constexpr uint8_t ADC_HALL_5V = 27;  // Hall transducer supply (ratiometric ref)
constexpr uint8_t ADC_V = 28;        // arc voltage transducer (optional)
}  // namespace pin

constexpr uint8_t kOutputs[] = {pin::K1_DRV,     pin::K2_DRV,    pin::LAMP_GREEN,
                                pin::LAMP_AMBER, pin::LAMP_BLUE, pin::LAMP_RED,
                                pin::FAN,        pin::UNLOCK,    pin::WELDER,
                                pin::PWM_FEED,   pin::PWM_VOLT};
constexpr uint8_t kInputs[] = {pin::SAFE_FB, pin::KEY_LIVE, pin::DOOR,  pin::GAS,
                               pin::FUME,    pin::K1_FB,    pin::K2_FB, pin::TOUCH_N,
                               pin::TRIP,    pin::MOTION};

constexpr uint32_t kWatchdogMs = 100;   // RP2040 hardware watchdog
constexpr uint32_t kAdcSamples = 16;    // oversampling per channel per ms
constexpr uint32_t kSerialBudget = 64;  // max bytes parsed per loop pass

wis::Core core;
wis::HallScale hall;
int32_t hall_zero_ppm = 0;  // offset measured at boot (relays are off then), as a share of full scale
uint32_t tx_dropped = 0;
bool boot_by_watchdog = false;

// ------------------------------------------------------------------ helpers --
static inline bool low(uint8_t p) { return digitalRead(p) == LOW; }

// Never block on USB: if the host is not reading, drop the line (counted)
// instead of stalling the loop - a stalled loop would be reset by the watchdog.
static void send_line(const char* s) {
  if (!Serial) return;  // no host connected (DTR low)
  const size_t n = strlen(s);
  if (static_cast<size_t>(Serial.availableForWrite()) < n + 1) {
    ++tx_dropped;
    return;
  }
  Serial.write(reinterpret_cast<const uint8_t*>(s), n);
  Serial.write('\n');
}

static void read_hall(int32_t* da, bool* ok) {
  uint32_t out_sum = 0, sup_sum = 0;
  for (uint32_t k = 0; k < kAdcSamples; ++k) {
    out_sum += analogRead(pin::ADC_I);
    sup_sum += analogRead(pin::ADC_HALL_5V);
  }
  int32_t raw = 0;
  hall.vnom_over_s_da = core.config().hall_da;
  *ok = wis::hall_current_da(out_sum, sup_sum, kAdcSamples, hall, &raw);
  const int64_t zero = static_cast<int64_t>(hall_zero_ppm) * hall.vnom_over_s_da / 1000000;
  *da = *ok ? raw - static_cast<int32_t>(zero) : 0;
}

static int32_t read_arc_voltage() {
  uint32_t sum = 0;
  for (uint32_t k = 0; k < kAdcSamples; ++k) sum += analogRead(pin::ADC_V);
  return wis::arc_voltage_dv(sum, kAdcSamples);
}

static wis::Inputs read_inputs() {
  wis::Inputs in;
  in.estop_ok = low(pin::SAFE_FB);
  in.key_live = low(pin::KEY_LIVE);
  in.door_closed = low(pin::DOOR);
  in.gas_ok = low(pin::GAS);
  in.fume_ok = low(pin::FUME);
  in.k1_released = low(pin::K1_FB);
  in.k2_released = low(pin::K2_FB);
  in.trip_ok = low(pin::TRIP);
  in.motion_ok = low(pin::MOTION);
  in.touch_raw = !low(pin::TOUCH_N);  // LED dark (HIGH) = touch / open / K2 off
  read_hall(&in.current_da, &in.current_valid);
  in.voltage_dv = read_arc_voltage();
  return in;
}

static void write_outputs(const wis::Outputs& o) {
  digitalWrite(pin::K1_DRV, o.trigger ? HIGH : LOW);
  digitalWrite(pin::K2_DRV, o.sense ? HIGH : LOW);
  digitalWrite(pin::LAMP_GREEN, o.lamp_green ? HIGH : LOW);
  digitalWrite(pin::LAMP_AMBER, o.lamp_amber ? HIGH : LOW);
  digitalWrite(pin::LAMP_BLUE, o.lamp_blue ? HIGH : LOW);
  digitalWrite(pin::LAMP_RED, o.lamp_red ? HIGH : LOW);
  digitalWrite(pin::FAN, o.fan ? HIGH : LOW);
  digitalWrite(pin::UNLOCK, o.unlock ? HIGH : LOW);
  digitalWrite(pin::WELDER, o.welder ? HIGH : LOW);
  analogWrite(pin::PWM_FEED, o.feed_mv);  // range is set to 10000, so 1 count = 1 mV
  analogWrite(pin::PWM_VOLT, o.volt_mv);
}

// --------------------------------------------------------------------- setup --
void setup() {
  // 1. Outputs OFF first: write LOW into the output latch, then enable the
  //    driver, so there is no glitch even for a microsecond.
  for (uint8_t p : kOutputs) {
    digitalWrite(p, LOW);
    pinMode(p, OUTPUT);
  }
  for (uint8_t p : kInputs) pinMode(p, INPUT_PULLUP);  // + external 10 k
  digitalWrite(LED_BUILTIN, LOW);
  pinMode(LED_BUILTIN, OUTPUT);

  boot_by_watchdog = watchdog_caused_reboot();
  analogReadResolution(12);
  analogWriteFreq(10000);
  analogWriteRange(wis::kSetMaxMv);
  Serial.begin(115200);  // USB CDC: the baud rate is nominal

  // 2. Hall zero offset: K1 is guaranteed off now, so the true current is 0.
  //    Only accept a small offset; a big one means a wiring/sensor problem
  //    and is left visible in STATUS rather than hidden.
  int32_t acc = 0, n_ok = 0;
  for (int k = 0; k < 16; ++k) {
    int32_t da = 0;
    bool ok = false;
    read_hall(&da, &ok);
    if (ok) { acc += da; ++n_ok; }
  }
  // +-20 A with the default 400 A sensor (1.5 % of full scale).
  const int32_t mean = acc / 16;
  if (n_ok == 16 && mean > -200 && mean < 200) {
    hall_zero_ppm = static_cast<int32_t>(static_cast<int64_t>(mean) * 1000000 / hall.vnom_over_s_da);
  }

  // 3. Start the hardware watchdog last (USB set-up above may take a while).
  rp2040.wdt_begin(kWatchdogMs);
}

// ---------------------------------------------------------------------- loop --
void loop() {
  rp2040.wdt_reset();
  const uint32_t now = millis();

  // Inputs -> core (all safety decisions happen inside core.step()).
  core.step(now, read_inputs());

  // Host commands. Bounded per pass so a flood cannot starve the loop.
  char resp[wis::kMaxResp];
  for (uint32_t k = 0; k < kSerialBudget && Serial.available() > 0; ++k) {
    const int c = Serial.read();
    if (c < 0) break;
    if (core.feed(static_cast<char>(c), now, resp, sizeof resp)) send_line(resp);
  }

  // Core -> pins, then async events to the host.
  write_outputs(core.outputs());
  char ev[wis::kEvLen];
  while (core.pop_event(ev, sizeof ev)) send_line(ev);

  // Tell a newly connected host whether we were reset by the watchdog.
  static bool announced = false;
  if (!announced && Serial) {
    send_line(boot_by_watchdog ? "EV BOOT WDT" : "EV BOOT POR");
    announced = true;
  }

  // On-board LED: 1 Hz = alive, 5 Hz = fault latched.
  const uint32_t half_period = core.fault() == wis::Fault::NONE ? 500 : 100;
  digitalWrite(LED_BUILTIN, ((now / half_period) & 1u) ? HIGH : LOW);
}

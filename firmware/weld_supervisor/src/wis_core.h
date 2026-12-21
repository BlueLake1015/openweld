// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 OpenWeld contributors
//
// wis_core.h - Weld I/O Supervisor (WIS) logic, free of any Arduino code.
//
// WHY THIS FILE EXISTS
//   The WIS sits between the PC, the safety chain and the TIG welder. It owns the
//   weld-trigger relay K1 and the touch-sense relay K2. Everything that decides
//   whether K1/K2 may be energised lives here, as plain C++17 with no hardware
//   access and no clock of its own:
//
//       Inputs (logical, already de-inverted)  --step(now_ms, in)-->  Outputs
//       host text line                         --handle_line()----->  reply text
//                                                                    + events
//
//   Time is *injected* (now_ms), so the unit tests can replay a 3 s arc-start
//   timeout in microseconds and check every boundary to the millisecond. The
//   Arduino sketch (weld_supervisor.ino) is only glue: it reads pins, calls this
//   code and writes pins.
//
// SAFETY PHILOSOPHY (read this before changing anything)
//   * This code is NOT the primary safety layer. The hardware already makes the
//     arc impossible without 24V_SAFE (safety relay), the key switch in LIVE and
//     K2 released (force-guided NC contact in K1's coil chain). The firmware adds
//     process supervision (heartbeat, no-arc, arc-lost, door, gas) and clear
//     diagnostics on top.
//   * Default = off. Every fault drops trigger and sense in the same call and
//     latches until RESET. Unknown input = unsafe value.
//   * The final output gate (update_outputs) re-checks every condition for K1,
//     even though the state machine should never ask for an unsafe output. The
//     fuzz test proves the gate never has to intervene.
//   * No heap, no exceptions, no recursion: bounded memory and time.
#pragma once

#include <cstddef>
#include <cstdint>

namespace wis {

// ---------------------------------------------------------------- constants --
constexpr const char* kFwVersion = "0.1.0";
constexpr int kProtoVersion = 1;

constexpr std::size_t kMaxLine = 80;   // host->WIS line limit, excluding '\n'
constexpr std::size_t kMaxResp = 200;  // longest reply (STATUS ~130 chars)
constexpr std::size_t kEvLen = 48;     // longest async event line
constexpr std::size_t kEvQueue = 16;   // event ring buffer depth

// Sense relay may only close when the welder output is dead: |I| < 2.0 A.
constexpr int32_t kSenseMaxCurrentDa = 20;
// Relay feedback (force-guided NC aux contact) must agree with the coil command
// within this time. Force-guided relays operate/release in ~10-25 ms.
constexpr uint32_t kRelayFbMs = 50;
// Touch input must be stable this long before its value is accepted.
constexpr uint32_t kTouchDebounceMs = 2;
// After K2 closes, ignore the touch input for this long: relay bounce plus the
// RC charge of the welder's output capacitance through R1 (see electrical/).
constexpr uint32_t kSenseSettleMs = 30;
// "Long ago" clamp for off-timestamps so uint32 millisecond wrap-around
// (every 49.7 days) can never make an old event look recent.
constexpr uint32_t kLongAgoMs = 1000000000u;  // ~11.6 days

// ------------------------------------------------------------------- enums --
enum class State : uint8_t { IDLE, ARMED, SENSE, ARC, FAULT };

enum class Fault : uint8_t {
  NONE,
  ESTOP,       // safety chain (24V_SAFE) lost while active
  HB_TIMEOUT,  // host silent for > hb_ms while active
  NO_ARC,      // trigger on, arc never reached arc_on within arc_start_ms
  ARC_LOST,    // arc established, then below arc_on for > arc_lost_ms
  DOOR,        // door opened while armed / arc on
  GAS,         // gas pressure lost while arc on (only if gas_required)
  INTERLOCK,   // trigger+sense requested together, or relay feedback mismatch
  KEY,         // key switched to DRY while trigger on
};

const char* state_name(State s);
const char* fault_name(Fault f);

// ------------------------------------------------------------------ inputs --
// Logical meaning, already converted from the active-low opto inputs by the
// sketch. The defaults are the *unsafe* readings so that a forgotten field can
// only ever block the arc, never enable it.
struct Inputs {
  bool estop_ok = false;     // 24V_SAFE present (safety relay closed)
  bool key_live = false;     // key switch contact 2: true = LIVE
  bool door_closed = false;  // door switch closed
  bool gas_ok = false;       // gas pressure switch closed (pressure OK)
  bool fume_ok = false;      // fume extractor running (informational only)
  bool touch_raw = true;     // opto LED dark: touching, open wire or K2 open
  bool k1_released = true;   // K1 force-guided NC aux closed (= de-energised)
  bool k2_released = true;   // K2 force-guided NC aux closed
  bool current_valid = false;// Hall sensor supply/reading plausible
  int32_t current_da = 0;    // arc current, 0.1 A units (sign = clamp direction)
  int32_t voltage_dv = 0;    // arc voltage, 0.1 V units (optional channel)
};

// ----------------------------------------------------------------- outputs --
struct Outputs {
  bool trigger = false;     // K1 coil: welder remote trigger
  bool sense = false;       // K2 coil: touch-sense circuit onto torch/work
  bool lamp_green = false;  // ready: no fault, safety chain OK, door closed
  bool lamp_amber = false;  // key in DRY (arc impossible)
  bool lamp_blue = false;   // trigger on (arc requested)
  bool lamp_red = false;    // fault latched or safety chain open
  bool plc_touch = false;   // to PAROL6 IN1: touch detected (sense settled)
  bool plc_arc_ok = false;  // to PAROL6 IN2: trigger on and arc current OK
};

// ------------------------------------------------------------------ config --
// All values are integers so the protocol needs no float parsing.
struct Config {
  int32_t arc_on_da = 100;     // arc "present" threshold, 0.1 A (10.0 A)
  int32_t arc_start_ms = 3000; // max time from trigger to arc
  int32_t arc_lost_ms = 200;   // max time below threshold once established
  int32_t hb_ms = 300;         // heartbeat timeout while active
  int32_t sense_gap_ms = 50;   // break-before-make gap between K1 and K2
  int32_t gas_required = 0;    // 1 = TRIG needs gas pressure switch closed
  int32_t relay_fb = 1;        // 1 = check K1/K2 feedback contacts
};

// --------------------------------------------------------------- LineReader --
// Assembles bytes into lines. '\r' is ignored (so CR LF and LF both work), a
// line longer than kMaxLine is discarded up to its '\n' and reported once.
class LineReader {
 public:
  enum class Result : uint8_t { NONE, LINE, TOO_LONG };
  Result feed(char c);
  const char* line() const { return buf_; }
  void reset();

 private:
  char buf_[kMaxLine + 1] = {0};
  std::size_t len_ = 0;
  bool overflow_ = false;
};

// -------------------------------------------------------------------- Core --
class Core {
 public:
  Core() = default;

  // Evaluate inputs and timers at time now_ms. Call at >= 100 Hz (the sketch
  // calls it ~1 kHz). now_ms is a free-running uint32 millisecond counter.
  void step(uint32_t now_ms, const Inputs& in);

  // Feed one received byte. Returns true when resp holds a reply line
  // (without '\n') that must be sent to the host.
  bool feed(char c, uint32_t now_ms, char* resp, std::size_t resp_len);

  // Execute one complete command line. Returns true if there is a reply
  // (HB and empty lines have none).
  bool handle_line(const char* line, uint32_t now_ms, char* resp,
                   std::size_t resp_len);

  // Pop the oldest queued async event ("EV ..."). Returns false if none.
  bool pop_event(char* out, std::size_t out_len);

  const Outputs& outputs() const { return out_; }
  const Config& config() const { return cfg_; }
  const Inputs& inputs() const { return in_; }
  State state() const;
  Fault fault() const { return fault_; }
  bool armed() const { return armed_; }
  // What the state machine asks for, before the final output gate.
  bool trigger_requested() const { return trig_; }
  bool sense_requested() const { return sense_; }
  bool arc_ok() const { return arc_ok_; }
  bool touch_reported() const;  // value of STATUS touch=
  uint32_t events_dropped() const { return ev_dropped_; }

  void format_status(char* out, std::size_t len) const;

 private:
  // helpers
  uint32_t since(uint32_t t) const { return now_ - t; }  // wrap-safe
  bool active() const { return armed_ || sense_ || trig_; }
  void init_once(uint32_t now);
  void latch(Fault f);
  void update_outputs();
  void emit(const char* kind, const char* value);  // queue "EV kind value"
  void set_trigger(bool on);
  void set_sense(bool on);
  void track_feedback();  // start/stop the relay-feedback mismatch timer

  // command handlers (each writes the reply into resp)
  void cmd_arm(char* resp, std::size_t n);
  void cmd_trig(bool on, char* resp, std::size_t n);
  void cmd_sense(bool on, char* resp, std::size_t n);
  void cmd_reset(char* resp, std::size_t n);
  void cmd_cfg(char** tok, int ntok, char* resp, std::size_t n);
  void cmd_diag(char* resp, std::size_t n) const;

  Config cfg_{};
  Inputs in_{};
  Outputs out_{};
  LineReader reader_{};

  bool started_ = false;   // init_once() ran (timestamps valid)
  bool ev_init_ = false;   // first step() ran (event baselines valid)
  uint32_t now_ = 0;

  bool armed_ = false;
  bool trig_ = false;
  bool sense_ = false;
  Fault fault_ = Fault::NONE;

  uint32_t last_cmd_ = 0;         // last valid command (heartbeat refresh)
  uint32_t trig_on_since_ = 0;
  uint32_t trig_off_since_ = 0;
  uint32_t sense_on_since_ = 0;
  uint32_t sense_off_since_ = 0;

  bool arc_ok_ = false;
  bool arc_established_ = false;
  bool arc_below_ = false;
  uint32_t arc_below_since_ = 0;

  bool touch_stable_ = true;      // debounced raw touch input
  bool touch_candidate_ = true;
  uint32_t touch_candidate_since_ = 0;

  bool fb_mismatch_ = false;
  uint32_t fb_mismatch_since_ = 0;

  // last values announced by events, so we only emit on change
  bool ev_estop_ = false, ev_key_ = false, ev_door_ = false;
  bool ev_arc_ = false, ev_touch_ = true;

  // event ring buffer
  char ev_[kEvQueue][kEvLen] = {{0}};
  std::size_t ev_head_ = 0, ev_count_ = 0;
  uint32_t ev_dropped_ = 0;
};

}  // namespace wis

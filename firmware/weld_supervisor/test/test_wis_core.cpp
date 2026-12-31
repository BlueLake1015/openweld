// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 OpenWeld contributors
//
// test_wis_core.cpp - host unit tests for the Weld I/O Supervisor logic.
//
// No framework: a TEST() macro registers functions, CHECK macros count checks
// and failures, main() runs everything and returns non-zero on any failure.
// Time is injected, so every timing boundary is tested to the millisecond.
//
//   make test                      # build + run (from firmware/weld_supervisor)
//   WIS_FUZZ_SEED=123 make test    # vary / reproduce the fuzz run
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <map>
#include <random>
#include <string>
#include <vector>

#include "../src/wis_analog.h"
#include "../src/wis_core.h"

using wis::Fault;
using wis::State;

// ------------------------------------------------------------ mini runner --
static int g_checks = 0;
static int g_failures = 0;
static const char* g_current_test = "";

std::ostream& operator<<(std::ostream& os, State s) { return os << wis::state_name(s); }
std::ostream& operator<<(std::ostream& os, Fault f) { return os << wis::fault_name(f); }

#define CHECK(cond)                                                                   \
  do {                                                                                \
    ++g_checks;                                                                       \
    if (!(cond)) {                                                                    \
      ++g_failures;                                                                   \
      std::cout << "  FAIL [" << g_current_test << "] " << __FILE__ << ":" << __LINE__ \
                << ": " #cond "\n";                                                   \
    }                                                                                 \
  } while (0)

#define CHECK_EQ(a, b)                                                                \
  do {                                                                                \
    ++g_checks;                                                                       \
    const auto _va = (a);                                                             \
    const auto _vb = (b);                                                             \
    if (!(_va == _vb)) {                                                              \
      ++g_failures;                                                                   \
      std::cout << "  FAIL [" << g_current_test << "] " << __FILE__ << ":" << __LINE__ \
                << ": " #a " == " #b "\n      got:  " << _va << "\n      want: " << _vb \
                << "\n";                                                              \
    }                                                                                 \
  } while (0)

#define CHECK_STR(a, b) CHECK_EQ(std::string(a), std::string(b))

struct TestCase {
  const char* name;
  void (*fn)();
};
static std::vector<TestCase>& registry() {
  static std::vector<TestCase> r;
  return r;
}
struct Registrar {
  Registrar(const char* n, void (*f)()) { registry().push_back({n, f}); }
};
#define TEST(name)                                 \
  static void name();                              \
  static Registrar registrar_##name(#name, &name); \
  static void name()

// -------------------------------------------------------------------- rig --
// A Core plus simulated inputs, a clock and ideal relays whose feedback
// contacts follow the coil outputs (unless auto_relays is turned off).
struct Rig {
  wis::Core c;
  wis::Inputs in;
  uint32_t t;
  bool auto_relays = true;
  std::vector<std::string> ev;

  static wis::Inputs healthy() {
    wis::Inputs i;
    i.estop_ok = true;
    i.key_live = true;
    i.door_closed = true;
    i.gas_ok = true;
    i.fume_ok = true;
    i.trip_ok = true;
    i.motion_ok = true;
    i.touch_raw = true;  // K2 open -> opto LED dark -> reads "touch"
    i.k1_released = true;
    i.k2_released = true;
    i.current_valid = true;
    i.current_da = 0;
    i.voltage_dv = 0;
    return i;
  }

  explicit Rig(uint32_t t0 = 1000, bool welder_warm = true) : in(healthy()), t(t0) {
    if (welder_warm) {  // most tests do not want to wait for the welder to start up
      char r[wis::kMaxResp];
      c.handle_line("CFG welder_ready_ms 0", t, r, sizeof r);
    }
    apply();
    ev.clear();
  }

  void sync_relays() {
    if (!auto_relays) return;
    in.k1_released = !c.outputs().trigger;
    in.k2_released = !c.outputs().sense;
  }
  void drain() {
    char e[wis::kEvLen];
    while (c.pop_event(e, sizeof e)) ev.emplace_back(e);
  }
  // Re-evaluate at the current time (after changing inputs).
  void apply() {
    c.step(t, in);
    sync_relays();
    drain();
  }
  // Advance time 1 ms at a time, stepping every millisecond like the sketch.
  void advance(uint32_t ms) {
    for (uint32_t k = 0; k < ms; ++k) {
      ++t;
      c.step(t, in);
      sync_relays();
      drain();
    }
  }
  // Advance with a heartbeat every 100 ms (a well-behaved host).
  void advance_hb(uint32_t ms) {
    while (ms > 0) {
      const uint32_t d = ms > 100 ? 100 : ms;
      advance(d);
      ms -= d;
      cmd("HB 7");
    }
  }
  std::string cmd(const char* line) {
    char r[wis::kMaxResp];
    const bool has = c.handle_line(line, t, r, sizeof r);
    sync_relays();
    drain();
    return has ? std::string(r) : std::string("<none>");
  }
  std::string cmd(const std::string& line) { return cmd(line.c_str()); }
  // Feed raw bytes through the line reader; returns all replies joined by '|'.
  std::string feed(const std::string& bytes) {
    std::string all;
    char r[wis::kMaxResp];
    for (char ch : bytes) {
      if (c.feed(ch, t, r, sizeof r)) {
        if (!all.empty()) all += "|";
        all += r;
      }
    }
    sync_relays();
    drain();
    return all;
  }
  bool saw(const std::string& e) const { return idx(e) >= 0; }
  int idx(const std::string& e) const {
    auto it = std::find(ev.begin(), ev.end(), e);
    return it == ev.end() ? -1 : static_cast<int>(it - ev.begin());
  }
  // ARM, TRIG 1 and establish the arc at 120 A. Leaves state ARC.
  void weld() {
    CHECK_STR(cmd("ARM"), "OK ARM");
    CHECK_STR(cmd("TRIG 1"), "OK TRIG 1");
    in.current_da = 1200;
    advance(1);
    CHECK_EQ(c.state(), State::ARC);
    CHECK(c.arc_ok());
  }
  void sense_on_settled() {
    CHECK_STR(cmd("SENSE 1"), "OK SENSE 1");
    in.touch_raw = false;  // LED lit: circuit healthy, not touching
    advance(wis::kSenseSettleMs);
  }
  bool all_off() const { return !c.outputs().trigger && !c.outputs().sense; }
};

// ------------------------------------------------------------ basic tests --
TEST(boot_defaults_are_safe) {
  wis::Core c;  // never stepped: everything must be off
  CHECK(!c.outputs().trigger);
  CHECK(!c.outputs().sense);
  CHECK_EQ(c.state(), State::IDLE);
  wis::Inputs unsafe;  // default-constructed inputs are the unsafe values
  CHECK(!unsafe.estop_ok && !unsafe.key_live && !unsafe.door_closed && !unsafe.current_valid);
  c.step(5, unsafe);
  CHECK(!c.outputs().trigger && !c.outputs().sense);
  CHECK(c.outputs().lamp_red);
  CHECK(c.outputs().lamp_amber);
  CHECK(!c.outputs().lamp_green);
  char r[wis::kMaxResp];
  c.handle_line("ARM", 6, r, sizeof r);
  CHECK_STR(r, "ERR ARM ESTOP");
}

TEST(hello_reply) {
  Rig r;
  CHECK_STR(r.cmd("HELLO"), std::string("OK HELLO openweld-wis ") + wis::kFwVersion + " proto=2");
}

TEST(status_format_exact) {
  Rig r(1000);
  CHECK_STR(r.cmd("STATUS"),
            "OK STATUS state=IDLE estop=1 key=LIVE door=1 gas=1 touch=1 arc=0 i=0 v=0 "
            "trig=0 sense=0 fault=NONE fume=1 trip=1 motion=1 welder=1 fan=0 unlock=1 feed=0 volt=0 t=1000");
  r.weld();
  r.in.voltage_dv = 112;
  r.in.current_da = -1234;  // reversed clamp: magnitude counts, sign reported
  r.apply();
  CHECK_STR(r.cmd("STATUS"),
            "OK STATUS state=ARC estop=1 key=LIVE door=1 gas=1 touch=1 arc=1 i=-1234 v=112 "
            "trig=1 sense=0 fault=NONE fume=1 trip=1 motion=1 welder=1 fan=1 unlock=0 feed=0 volt=0 t=1001");
  r.in.key_live = false;
  r.in.gas_ok = false;
  r.apply();
  CHECK_STR(r.cmd("STATUS"),
            "OK STATUS state=FAULT estop=1 key=DRY door=1 gas=0 touch=1 arc=1 i=-1234 v=112 "
            "trig=0 sense=0 fault=KEY fume=1 trip=1 motion=1 welder=1 fan=1 unlock=0 feed=0 volt=0 t=1001");
  // Worst-case length (longest names, extreme numbers) still fits untruncated.
  Rig w(4294967000u);
  w.cmd("ARM");
  w.in.current_da = -2147483647;
  w.in.voltage_dv = -2147483647;
  w.in.current_valid = false;  // otherwise current without a trigger is a fault of its own
  w.advance(301);  // HB_TIMEOUT: the longest fault name
  const std::string s = w.cmd("STATUS");
  CHECK(s.size() + 1 < wis::kMaxResp);
  CHECK(s.find("t=4294967301") == std::string::npos);  // wrapped
  CHECK(s.find("i=-2147483647 v=-2147483647") != std::string::npos);
  CHECK(s.find("fault=HB_TIMEOUT") != std::string::npos);
  CHECK_STR(s.substr(s.rfind(' ')), " t=5");  // 4294967000+301 wraps to 5
}

TEST(diag_reply) {
  Rig r;
  CHECK_STR(r.cmd("DIAG"),
            "OK DIAG raw_touch=1 k1fb=0 k2fb=0 fume=1 iok=1 armed=0 hb_age=0 evdrop=0");
}

// ------------------------------------------------------------------- ARM --
TEST(arm_rules) {
  Rig r;
  r.in.key_live = false;
  r.apply();
  CHECK_STR(r.cmd("ARM"), "OK ARM");  // DRY may arm (dry run, sensing)
  CHECK_EQ(r.c.state(), State::ARMED);
  CHECK_STR(r.cmd("ARM"), "OK ARM");  // idempotent
  CHECK_STR(r.cmd("DISARM"), "OK DISARM");
  CHECK_EQ(r.c.state(), State::IDLE);

  r.in.estop_ok = false;
  r.apply();
  CHECK_STR(r.cmd("ARM"), "ERR ARM ESTOP");
  r.in.estop_ok = true;
  r.in.door_closed = false;
  r.apply();
  CHECK_STR(r.cmd("ARM"), "ERR ARM DOOR");
  CHECK_EQ(r.c.fault(), Fault::NONE);  // a refused ARM is not a fault
  r.in.door_closed = true;
  r.apply();
  CHECK_STR(r.cmd("SENSE 1"), "OK SENSE 1");
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG INTERLOCK");  // creates a latched fault
  CHECK_STR(r.cmd("ARM"), "ERR ARM FAULT");
}

// ------------------------------------------------------------ TRIG paths --
TEST(trig_refusal_fault) {
  Rig r;
  r.cmd("ARM");
  r.advance(301);  // HB timeout
  CHECK_EQ(r.c.fault(), Fault::HB_TIMEOUT);
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG FAULT");
  CHECK_STR(r.cmd("TRIG 0"), "OK TRIG 0");  // off is always accepted
  CHECK(r.all_off());
}

TEST(trig_refusal_interlock_latches_fault) {
  Rig r;
  r.cmd("ARM");
  CHECK_STR(r.cmd("SENSE 1"), "OK SENSE 1");
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG INTERLOCK");
  CHECK_EQ(r.c.fault(), Fault::INTERLOCK);
  CHECK(r.saw("EV FAULT INTERLOCK"));
  CHECK(r.all_off());  // sense dropped as well
  CHECK_EQ(r.c.state(), State::FAULT);
}

TEST(trig_refusal_estop) {
  Rig r;
  r.in.estop_ok = false;
  r.apply();
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG ESTOP");
}

TEST(trig_refusal_not_armed) {
  Rig r;
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG NOT_ARMED");
  CHECK(r.all_off());
}

TEST(trig_refusal_key_dry) {
  Rig r;
  r.in.key_live = false;
  r.apply();
  r.cmd("ARM");
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG KEY_DRY");
  CHECK_EQ(r.c.state(), State::ARMED);  // a refusal is not a fault
  CHECK(r.all_off());
}

TEST(trig_refusal_door) {
  Rig r;
  r.in.door_closed = false;
  r.apply();
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG DOOR");  // reported before NOT_ARMED
  CHECK_EQ(r.c.fault(), Fault::NONE);
  // Opening the door while ARMED is a fault, so TRIG then reports FAULT.
  r.in.door_closed = true;
  r.apply();
  r.cmd("ARM");
  r.in.door_closed = false;
  r.apply();
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG FAULT");
  CHECK_EQ(r.c.fault(), Fault::DOOR);
}

TEST(trig_refusal_gas_when_required) {
  Rig r;
  CHECK_STR(r.cmd("CFG gas_required 1"), "OK CFG gas_required 1");
  r.in.gas_ok = false;
  r.apply();
  r.cmd("ARM");
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG GAS");
  r.cmd("DISARM");
  CHECK_STR(r.cmd("CFG gas_required 0"), "OK CFG gas_required 0");
  r.cmd("ARM");
  CHECK_STR(r.cmd("TRIG 1"), "OK TRIG 1");  // not required -> ignored
}

TEST(trig_refusal_current_sensor) {
  Rig r;
  r.cmd("ARM");
  r.in.current_valid = false;
  r.apply();
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG I_SENSOR");
}

TEST(trig_refusal_sense_gap_and_relay_fb) {
  Rig r;
  r.cmd("ARM");
  r.cmd("SENSE 1");
  r.advance(10);
  r.cmd("SENSE 0");
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG SENSE_GAP");
  r.advance(60);
  r.cmd("HB 1");
  r.auto_relays = false;
  r.in.k2_released = false;  // K2 aux says "still energised"
  r.c.step(r.t, r.in);       // same ms: mismatch timer just started
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG RELAY_FB");
  r.in.k2_released = true;
  r.apply();
  CHECK_STR(r.cmd("TRIG 1"), "OK TRIG 1");
}

TEST(trig_off_always_accepted) {
  Rig r;
  CHECK_STR(r.cmd("TRIG 0"), "OK TRIG 0");  // IDLE
  r.in.estop_ok = false;
  r.apply();
  CHECK_STR(r.cmd("TRIG 0"), "OK TRIG 0");  // estop open
  r.in.estop_ok = true;
  r.apply();
  r.weld();
  CHECK_STR(r.cmd("TRIG 0"), "OK TRIG 0");
  CHECK_EQ(r.c.state(), State::ARMED);
  CHECK(r.all_off());
}

// ----------------------------------------------------------- SENSE paths --
TEST(sense_allowed_from_idle_and_armed) {
  Rig r;
  CHECK_STR(r.cmd("SENSE 1"), "OK SENSE 1");
  CHECK_EQ(r.c.state(), State::SENSE);
  CHECK_STR(r.cmd("SENSE 1"), "OK SENSE 1");  // idempotent
  CHECK_STR(r.cmd("SENSE 0"), "OK SENSE 0");
  CHECK_EQ(r.c.state(), State::IDLE);
  r.cmd("ARM");
  CHECK_STR(r.cmd("SENSE 1"), "OK SENSE 1");
  CHECK_EQ(r.c.state(), State::SENSE);
  CHECK_STR(r.cmd("SENSE 0"), "OK SENSE 0");
  CHECK_EQ(r.c.state(), State::ARMED);  // back to ARMED, not IDLE
  // Sense works with the key in DRY (dry-run touch search).
  r.in.key_live = false;
  r.apply();
  CHECK_STR(r.cmd("SENSE 1"), "OK SENSE 1");
}

TEST(sense_refusals) {
  {
    Rig r;
    r.cmd("ARM");
    r.advance(301);
    CHECK_STR(r.cmd("SENSE 1"), "ERR SENSE FAULT");
    CHECK_STR(r.cmd("SENSE 0"), "OK SENSE 0");
  }
  {
    Rig r;
    r.weld();
    CHECK_STR(r.cmd("SENSE 1"), "ERR SENSE INTERLOCK");
    CHECK_EQ(r.c.fault(), Fault::INTERLOCK);
    CHECK(r.all_off());
  }
  {
    Rig r;
    r.in.estop_ok = false;
    r.apply();
    CHECK_STR(r.cmd("SENSE 1"), "ERR SENSE ESTOP");
  }
  {
    Rig r;
    r.in.current_valid = false;
    r.apply();
    CHECK_STR(r.cmd("SENSE 1"), "ERR SENSE I_SENSOR");
  }
  {
    Rig r;  // current limit is |I| < 5.0 A, either sign
    r.in.current_da = 50;
    r.apply();
    CHECK_STR(r.cmd("SENSE 1"), "ERR SENSE CURRENT");
    r.in.current_da = -50;
    r.apply();
    CHECK_STR(r.cmd("SENSE 1"), "ERR SENSE CURRENT");
    r.in.current_da = -49;
    r.apply();
    CHECK_STR(r.cmd("SENSE 1"), "OK SENSE 1");
  }
  {
    Rig r;
    r.auto_relays = false;
    r.in.k1_released = false;  // K1 looks welded/energised
    r.c.step(r.t, r.in);
    CHECK_STR(r.cmd("SENSE 1"), "ERR SENSE RELAY_FB");
  }
}

TEST(break_before_make_gap_both_directions) {
  Rig r;
  r.cmd("ARM");
  // trigger -> sense
  CHECK_STR(r.cmd("TRIG 1"), "OK TRIG 1");
  r.advance(5);
  CHECK_STR(r.cmd("TRIG 0"), "OK TRIG 0");
  const uint32_t t_off = r.t;
  r.advance(49);
  CHECK_EQ(r.t - t_off, 49u);
  CHECK_STR(r.cmd("SENSE 1"), "ERR SENSE TRIG_GAP");
  r.advance(1);
  CHECK_STR(r.cmd("SENSE 1"), "OK SENSE 1");
  // sense -> trigger
  r.advance(5);
  CHECK_STR(r.cmd("SENSE 0"), "OK SENSE 0");
  r.advance(49);
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG SENSE_GAP");
  r.advance(1);
  CHECK_STR(r.cmd("TRIG 1"), "OK TRIG 1");
  // A longer configured gap is honoured too.
  r.cmd("TRIG 0");
  r.cmd("DISARM");
  CHECK_STR(r.cmd("CFG sense_gap_ms 120"), "OK CFG sense_gap_ms 120");
  r.cmd("ARM");
  r.advance_hb(119);
  CHECK_STR(r.cmd("SENSE 1"), "ERR SENSE TRIG_GAP");
  r.advance(1);
  CHECK_STR(r.cmd("SENSE 1"), "OK SENSE 1");
}

// ------------------------------------------------------------- heartbeat --
static void hb_boundary_from(const char* what) {
  Rig r;
  if (std::string(what) == "ARMED") {
    r.cmd("ARM");
  } else if (std::string(what) == "SENSE") {
    r.cmd("SENSE 1");
  } else {
    r.weld();  // ARC
  }
  CHECK_STR(state_name(r.c.state()), what);
  CHECK_STR(r.cmd("HB 0"), "<none>");
  const uint32_t t0 = r.t;  // last command time
  r.advance(300);
  CHECK_EQ(r.c.fault(), Fault::NONE);  // exactly hb_ms: still fine
  CHECK_STR(state_name(r.c.state()), what);
  r.advance(1);  // hb_ms + 1
  CHECK_EQ(r.t - t0, 301u);
  CHECK_EQ(r.c.fault(), Fault::HB_TIMEOUT);
  CHECK(r.saw("EV FAULT HB_TIMEOUT"));
  CHECK(r.all_off());
  CHECK_EQ(r.c.state(), State::FAULT);
}

TEST(hb_timeout_from_armed) { hb_boundary_from("ARMED"); }
TEST(hb_timeout_from_sense) { hb_boundary_from("SENSE"); }
TEST(hb_timeout_from_arc) { hb_boundary_from("ARC"); }

TEST(hb_not_required_when_idle) {
  Rig r;
  r.advance(10000);
  CHECK_EQ(r.c.fault(), Fault::NONE);
  CHECK_STR(r.cmd("ARM"), "OK ARM");  // ARM itself refreshes the watchdog
  r.advance(300);
  CHECK_EQ(r.c.fault(), Fault::NONE);
}

TEST(hb_keeps_alive_and_what_refreshes) {
  Rig r;
  r.weld();
  r.advance_hb(10000);  // 10 s weld with HB every 100 ms
  CHECK_EQ(r.c.fault(), Fault::NONE);
  CHECK_EQ(r.c.state(), State::ARC);
  // A refused but well-formed command proves the host is alive -> refresh.
  r.advance(250);
  CHECK_STR(r.cmd("SENSE 0"), "OK SENSE 0");
  r.advance(250);
  CHECK_STR(r.cmd("STATUS").substr(0, 9), "OK STATUS");
  const uint32_t t_last = r.t;
  // Garbage and malformed commands do NOT refresh.
  r.advance(200);
  CHECK_STR(r.cmd("BLAH"), "ERR UNKNOWN");
  r.advance(50);
  CHECK_STR(r.cmd("HB x"), "ERR HB ARGS");
  r.advance(49);
  CHECK_STR(r.cmd("TRIG 7"), "ERR TRIG ARGS");
  r.advance(1);
  CHECK_EQ(r.t - t_last, 300u);
  CHECK_EQ(r.c.fault(), Fault::NONE);
  r.advance(1);
  CHECK_EQ(r.c.fault(), Fault::HB_TIMEOUT);
}

TEST(hb_late_heartbeat_cannot_rescue) {
  Rig r;
  r.cmd("ARM");
  r.t += 301;  // no steps in between (e.g. a stalled loop): handle_line steps first
  CHECK_STR(r.cmd("HB 2"), "<none>");
  CHECK_EQ(r.c.fault(), Fault::HB_TIMEOUT);
}

TEST(hb_configurable) {
  Rig r;
  CHECK_STR(r.cmd("CFG hb_ms 1000"), "OK CFG hb_ms 1000");
  r.cmd("ARM");
  r.advance(1000);
  CHECK_EQ(r.c.fault(), Fault::NONE);
  r.advance(1);
  CHECK_EQ(r.c.fault(), Fault::HB_TIMEOUT);
}

// ------------------------------------------------------- arc supervision --
TEST(no_arc_boundary) {
  Rig r;
  r.cmd("ARM");
  CHECK_STR(r.cmd("TRIG 1"), "OK TRIG 1");
  const uint32_t t0 = r.t;
  r.in.current_da = 99;  // 9.9 A: below the 10.0 A threshold
  r.advance_hb(2999);
  CHECK_EQ(r.t - t0, 2999u);
  CHECK_EQ(r.c.fault(), Fault::NONE);
  r.advance(1);  // exactly arc_start_ms with no arc ever seen
  CHECK_EQ(r.c.fault(), Fault::NO_ARC);
  CHECK(r.all_off());
}

TEST(no_arc_arc_just_in_time) {
  Rig r;
  r.cmd("ARM");
  r.cmd("TRIG 1");
  r.advance_hb(2998);
  r.in.current_da = 100;  // exactly 10.0 A counts as arc
  r.advance(1);           // t0 + 2999
  CHECK(r.saw("EV ARC 1"));
  r.advance_hb(5000);
  CHECK_EQ(r.c.fault(), Fault::NONE);
  CHECK_EQ(r.c.state(), State::ARC);
}

TEST(no_arc_configurable) {
  Rig r;
  CHECK_STR(r.cmd("CFG arc_start_ms 500"), "OK CFG arc_start_ms 500");
  r.cmd("ARM");
  r.cmd("TRIG 1");
  r.advance_hb(499);
  CHECK_EQ(r.c.fault(), Fault::NONE);
  r.advance(1);
  CHECK_EQ(r.c.fault(), Fault::NO_ARC);
}

TEST(arc_lost_boundary) {
  Rig r;
  r.weld();
  r.advance_hb(1000);
  r.in.current_da = 50;  // arc collapses
  r.advance(1);
  const uint32_t t_drop = r.t;
  CHECK(r.saw("EV ARC 0"));
  r.advance(199);
  r.cmd("HB 3");
  r.advance(1);  // exactly arc_lost_ms below threshold
  CHECK_EQ(r.t - t_drop, 200u);
  CHECK_EQ(r.c.fault(), Fault::NONE);
  r.advance(1);  // arc_lost_ms + 1
  CHECK_EQ(r.c.fault(), Fault::ARC_LOST);
  CHECK(r.all_off());
}

TEST(arc_lost_recovers_and_timer_restarts) {
  Rig r;
  r.weld();
  r.in.current_da = 0;
  r.advance(201);  // first low sample + 200 ms: still OK
  CHECK_EQ(r.c.fault(), Fault::NONE);
  r.in.current_da = 1200;
  r.advance(1);  // arc back: timer cleared
  r.cmd("HB 4");
  r.in.current_da = 0;
  r.advance(201);
  CHECK_EQ(r.c.fault(), Fault::NONE);  // a fresh 200 ms window, not cumulative
  r.advance(1);
  CHECK_EQ(r.c.fault(), Fault::ARC_LOST);
}

TEST(arc_threshold_configurable_and_sensor_loss) {
  Rig r;
  CHECK_STR(r.cmd("CFG arc_on_da 300"), "OK CFG arc_on_da 300");
  r.cmd("ARM");
  r.cmd("TRIG 1");
  r.in.current_da = 299;
  r.advance(5);
  CHECK(!r.c.arc_ok());
  r.in.current_da = 300;
  r.advance(1);
  CHECK(r.c.arc_ok());
  r.cmd("HB 1");
  r.in.current_valid = false;  // Hall sensor supply fails mid-weld
  r.advance(201);
  CHECK_EQ(r.c.fault(), Fault::NONE);
  r.advance(1);
  CHECK_EQ(r.c.fault(), Fault::ARC_LOST);
}

// -------------------------------------------------- interrupts during ARC --
TEST(estop_during_arc) {
  Rig r;
  r.weld();
  r.in.estop_ok = false;
  r.apply();  // the very same step
  CHECK(r.all_off());
  CHECK_EQ(r.c.fault(), Fault::ESTOP);
  CHECK(r.idx("EV ESTOP 0") >= 0);
  CHECK(r.idx("EV ESTOP 0") < r.idx("EV FAULT ESTOP"));  // cause before effect
  CHECK(r.c.outputs().lamp_red);
  CHECK(!r.c.outputs().lamp_blue);
  CHECK_STR(r.cmd("RESET"), "ERR RESET ESTOP");  // chain still open
  r.in.estop_ok = true;
  r.apply();
  CHECK_STR(r.cmd("RESET"), "OK RESET");
  CHECK_EQ(r.c.state(), State::IDLE);  // must ARM again
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG NOT_ARMED");
}

TEST(estop_in_idle_is_not_a_fault) {
  Rig r;
  r.in.estop_ok = false;
  r.apply();
  CHECK(r.saw("EV ESTOP 0"));
  CHECK_EQ(r.c.fault(), Fault::NONE);
  CHECK(r.c.outputs().lamp_red);
  CHECK(!r.c.outputs().lamp_green);
}

TEST(estop_during_sense) {
  Rig r;
  r.sense_on_settled();
  r.in.estop_ok = false;
  r.apply();
  CHECK_EQ(r.c.fault(), Fault::ESTOP);
  CHECK(r.all_off());
}

TEST(key_dry_during_arc) {
  Rig r;
  r.weld();
  r.in.key_live = false;
  r.apply();
  CHECK(r.all_off());
  CHECK_EQ(r.c.fault(), Fault::KEY);
  CHECK(r.idx("EV KEY DRY") >= 0);
  CHECK(r.idx("EV KEY DRY") < r.idx("EV FAULT KEY"));
  CHECK(r.c.outputs().lamp_amber);
}

TEST(key_change_disarms) {
  Rig r;
  r.in.key_live = false;
  r.apply();
  r.cmd("ARM");  // dry-run arm
  r.in.key_live = true;
  r.apply();
  CHECK(r.saw("EV KEY LIVE"));
  CHECK_EQ(r.c.state(), State::IDLE);  // not a fault, but no longer armed
  CHECK_EQ(r.c.fault(), Fault::NONE);
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG NOT_ARMED");
  CHECK_STR(r.cmd("ARM"), "OK ARM");
  CHECK_STR(r.cmd("TRIG 1"), "OK TRIG 1");
}

TEST(door_opened_during_arc_armed_and_sense) {
  {
    Rig r;
    r.weld();
    r.in.door_closed = false;
    r.apply();
    CHECK_EQ(r.c.fault(), Fault::DOOR);
    CHECK(r.all_off());
    CHECK(r.saw("EV DOOR 0"));
  }
  {
    Rig r;
    r.cmd("ARM");
    r.in.door_closed = false;
    r.apply();
    CHECK_EQ(r.c.fault(), Fault::DOOR);
  }
  {
    Rig r;  // touch-sensing from IDLE does not need the door (12 V, no arc)
    r.sense_on_settled();
    r.in.door_closed = false;
    r.apply();
    CHECK_EQ(r.c.fault(), Fault::NONE);
    CHECK(r.c.outputs().sense);
  }
}

TEST(gas_lost_during_arc) {
  Rig r;
  r.cmd("CFG gas_required 1");
  r.weld();
  r.in.gas_ok = false;
  r.apply();
  CHECK_EQ(r.c.fault(), Fault::GAS);
  CHECK(r.all_off());
  Rig q;  // not required: ignored
  q.weld();
  q.in.gas_ok = false;
  q.apply();
  CHECK_EQ(q.c.fault(), Fault::NONE);
  CHECK(q.c.outputs().trigger);
}

// ---------------------------------------------------------- fault latch --
TEST(fault_latch_and_reset_rules) {
  Rig r;
  CHECK_STR(r.cmd("RESET"), "OK RESET");  // nothing to reset
  r.weld();
  r.in.door_closed = false;
  r.apply();
  CHECK_EQ(r.c.fault(), Fault::DOOR);
  r.in.door_closed = true;  // cause removed ...
  r.advance(100);
  CHECK_EQ(r.c.fault(), Fault::DOOR);  // ... fault stays latched
  CHECK(r.all_off());
  // A second cause does not overwrite the first fault code.
  r.in.estop_ok = false;
  r.apply();
  CHECK_EQ(r.c.fault(), Fault::DOOR);
  CHECK_STR(r.cmd("RESET"), "ERR RESET ESTOP");
  CHECK_EQ(r.c.fault(), Fault::DOOR);
  r.in.estop_ok = true;
  r.apply();
  CHECK_STR(r.cmd("RESET"), "OK RESET");
  CHECK_EQ(r.c.fault(), Fault::NONE);
  CHECK_EQ(r.c.state(), State::IDLE);
  // Commands that would act are refused while faulted; DISARM/TRIG 0/SENSE 0 OK.
  r.cmd("ARM");
  r.advance(301);
  CHECK_STR(r.cmd("DISARM"), "OK DISARM");
  CHECK_EQ(r.c.state(), State::FAULT);  // DISARM does not clear a fault
  CHECK_STR(r.cmd("SENSE 0"), "OK SENSE 0");
  CHECK_STR(r.cmd("STATUS").find("fault=HB_TIMEOUT") != std::string::npos ? "y" : "n", "y");
  // No HB needed while FAULT.
  r.advance(5000);
  CHECK_STR(r.cmd("RESET"), "OK RESET");
}

TEST(interlock_trig_during_sense_and_sense_during_trig) {
  Rig r;
  r.cmd("ARM");
  r.cmd("SENSE 1");
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG INTERLOCK");
  CHECK(r.all_off());
  r.cmd("RESET");
  r.cmd("ARM");
  r.advance(60);
  r.cmd("TRIG 1");
  CHECK_STR(r.cmd("SENSE 1"), "ERR SENSE INTERLOCK");
  CHECK(r.all_off());
  CHECK_EQ(r.c.fault(), Fault::INTERLOCK);
}

TEST(relay_feedback_mismatch) {
  {
    Rig r;  // K1 never pulls in (e.g. coil chain open)
    r.auto_relays = false;
    r.cmd("ARM");
    CHECK_STR(r.cmd("TRIG 1"), "OK TRIG 1");
    r.advance(49);
    CHECK_EQ(r.c.fault(), Fault::NONE);
    r.advance(1);
    CHECK_EQ(r.c.fault(), Fault::INTERLOCK);
    CHECK(r.all_off());
  }
  {
    Rig r;  // welded K1 contact while idle: dangerous, report it
    r.auto_relays = false;
    r.in.k1_released = false;
    r.apply();
    r.advance(49);
    CHECK_EQ(r.c.fault(), Fault::NONE);
    r.advance(1);
    CHECK_EQ(r.c.fault(), Fault::INTERLOCK);
    CHECK_STR(r.cmd("RESET"), "OK RESET");
    r.advance(1);  // cause persists -> re-latches immediately
    CHECK_EQ(r.c.fault(), Fault::INTERLOCK);
  }
  {
    Rig r;  // relay released within the window: fine
    r.auto_relays = false;
    r.cmd("SENSE 1");
    r.advance(20);
    r.in.k2_released = false;  // K2 picked up after 20 ms
    r.advance(100);
    r.cmd("HB 5");
    CHECK_EQ(r.c.fault(), Fault::NONE);
  }
  {
    Rig r;  // feedback check disabled (bench without relays)
    r.auto_relays = false;
    r.in.k1_released = false;
    r.in.k2_released = false;
    r.apply();
    CHECK_STR(r.cmd("CFG relay_fb 0"), "OK CFG relay_fb 0");
    r.advance(1000);
    CHECK_EQ(r.c.fault(), Fault::NONE);
  }
}

// ------------------------------------------------------------ touch sense --
TEST(touch_events_settle_and_debounce) {
  Rig r;
  r.cmd("ARM");
  CHECK_STR(r.cmd("SENSE 1"), "OK SENSE 1");
  // Relay bounce in the first ms must not produce events.
  r.in.touch_raw = false;
  r.advance(3);
  r.in.touch_raw = true;
  r.advance(3);
  r.in.touch_raw = false;
  r.advance(10);
  CHECK(!r.saw("EV TOUCH 0") && !r.saw("EV TOUCH 1"));
  CHECK(r.cmd("STATUS").find("touch=1") != std::string::npos);  // not proven yet
  r.advance(wis::kSenseSettleMs - 16);  // reach the settle time
  CHECK(r.saw("EV TOUCH 0"));
  CHECK(r.cmd("STATUS").find("touch=0") != std::string::npos);
  // A 1 ms glitch is filtered, 2 ms is a touch.
  // Debounce: a new value is accepted when seen at t, t+1 and t+2 (stable
  // for kTouchDebounceMs = 2 ms). A two-sample glitch is filtered.
  r.ev.clear();
  r.in.touch_raw = true;
  r.advance(2);
  r.in.touch_raw = false;
  r.advance(5);
  CHECK(!r.saw("EV TOUCH 1"));
  r.in.touch_raw = true;
  r.advance(2);
  CHECK(!r.saw("EV TOUCH 1"));
  r.advance(1);
  CHECK(r.saw("EV TOUCH 1"));
  CHECK(r.cmd("STATUS").find("touch=1") != std::string::npos);
  // Sense off: no more touch events.
  r.cmd("SENSE 0");
  r.ev.clear();
  r.in.touch_raw = false;
  r.advance(10);
  r.in.touch_raw = true;
  r.advance(10);
  CHECK(r.ev.empty());
}

TEST(touch_open_wire_never_reports_clear) {
  Rig r;
  r.cmd("SENSE 1");
  r.in.touch_raw = true;  // broken lead: LED never lights
  r.advance_hb(500);
  CHECK(!r.saw("EV TOUCH 0"));
  CHECK(!r.saw("EV TOUCH 1"));  // baseline already "dark": no false edge
  CHECK(r.cmd("STATUS").find("touch=1") != std::string::npos);
}

// ----------------------------------------------------------------- lamps --
TEST(lamps) {
  Rig r;
  const auto& o = r.c.outputs();
  CHECK(o.lamp_green && !o.lamp_amber && !o.lamp_blue && !o.lamp_red);
  r.in.key_live = false;
  r.apply();
  CHECK(o.lamp_amber);
  r.in.key_live = true;
  r.apply();
  r.cmd("ARM");
  r.cmd("TRIG 1");
  CHECK(o.lamp_blue);
  r.in.current_da = 1500;
  r.advance(1);
  r.in.door_closed = false;
  r.apply();
  CHECK(o.lamp_red && !o.lamp_green && !o.lamp_blue);
}

// -------------------------------------------------------- MIG and the cell --
TEST(welder_needs_time_to_start) {
  Rig r(1000, false);  // key LIVE since t = 1000
  r.cmd("ARM");
  r.advance_hb(4999);
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG WELDER_START");
  r.advance(1);
  CHECK_STR(r.cmd("TRIG 1"), "OK TRIG 1");
  // Turning the key off and on starts the wait again: KM3 has opened.
  r.cmd("TRIG 0");
  r.in.key_live = false;
  r.apply();
  r.in.key_live = true;
  r.apply();
  r.cmd("ARM");
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG WELDER_START");
}

TEST(torch_coupling_stops_everything) {
  Rig r;
  r.in.trip_ok = false;
  r.apply();
  CHECK_STR(r.cmd("ARM"), "ERR ARM TRIP");
  r.in.trip_ok = true;
  r.apply();
  r.weld();
  r.in.trip_ok = false;
  r.apply();
  CHECK_EQ(r.c.fault(), Fault::TRIP);
  CHECK(r.all_off());
  Rig d;  // also while armed without an arc, so that a dry run stops too
  d.in.key_live = false;
  d.apply();
  d.cmd("ARM");
  d.in.trip_ok = false;
  d.apply();
  CHECK_EQ(d.c.fault(), Fault::TRIP);
}

TEST(motion_controller_must_be_healthy) {
  Rig r;
  r.cmd("ARM");
  r.in.motion_ok = false;
  r.apply();
  CHECK_EQ(r.c.fault(), Fault::NONE);  // no arc yet: only the trigger is refused
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG MOTION");
  r.in.motion_ok = true;
  r.apply();
  r.cmd("TRIG 1");
  r.in.motion_ok = false;
  r.apply();
  CHECK_EQ(r.c.fault(), Fault::MOTION);
  CHECK(r.all_off());
}

TEST(fume_extraction) {
  Rig r;
  r.cmd("CFG fume_required 1");
  r.in.fume_ok = false;
  r.apply();
  CHECK(!r.c.outputs().fan);
  r.cmd("ARM");
  CHECK(r.c.outputs().fan);  // the fan starts when the machine is armed
  CHECK_STR(r.cmd("TRIG 1"), "ERR TRIG FUME");
  r.in.fume_ok = true;
  r.apply();
  r.cmd("TRIG 1");
  r.in.current_da = 1300;
  r.advance_hb(1000);
  r.in.fume_ok = false;
  r.apply();
  CHECK_EQ(r.c.fault(), Fault::FUME);
  r.in.current_da = 0;
  r.advance(1);
  const uint32_t t0 = r.t;
  r.advance(59998);
  CHECK(r.c.outputs().fan);  // runs on
  r.advance(3);
  CHECK(!r.c.outputs().fan && r.t - t0 > 60000);
}

TEST(fan_stays_off_in_a_dry_run) {
  Rig r;
  r.in.key_live = false;
  r.apply();
  r.cmd("ARM");
  CHECK(!r.c.outputs().fan);
}

TEST(door_lock) {
  Rig r;
  CHECK(r.c.outputs().unlock);  // nothing has happened yet
  r.weld();
  CHECK(!r.c.outputs().unlock);
  r.cmd("TRIG 0");
  r.in.current_da = 0;
  r.advance(1);
  r.cmd("DISARM");
  r.advance(9998);
  CHECK(!r.c.outputs().unlock);  // still hot, still fume
  r.advance(3);
  CHECK(r.c.outputs().unlock);
  r.cmd("SENSE 1");
  CHECK(!r.c.outputs().unlock);
}

TEST(stuck_wire) {
  Rig r;
  r.weld();
  r.in.voltage_dv = 30;  // off by default: no voltage sensor, no fault
  r.advance_hb(2000);
  CHECK_EQ(r.c.fault(), Fault::NONE);
  r.cmd("TRIG 0");
  r.cmd("DISARM");
  CHECK_STR(r.cmd("CFG stub_dv 100"), "OK CFG stub_dv 100");
  r.in.current_da = 0;
  r.advance(60);
  r.in.voltage_dv = 190;
  r.weld();
  for (int k = 0; k < 50; ++k) {  // short circuits of normal length
    r.in.voltage_dv = 20;
    r.advance(15);
    r.in.voltage_dv = 190;
    r.advance(10);
    r.cmd("HB 1");
  }
  CHECK_EQ(r.c.fault(), Fault::NONE);
  r.in.voltage_dv = 20;
  r.advance(1);
  r.advance(299);
  r.cmd("HB 1");
  r.advance(1);
  CHECK_EQ(r.c.fault(), Fault::NONE);  // exactly stub_ms
  r.advance(1);
  CHECK_EQ(r.c.fault(), Fault::STUBBED);
}

TEST(current_after_trigger_off_takes_the_welder_mains_away) {
  Rig r;
  r.weld();
  r.cmd("TRIG 0");
  r.advance_hb(1000);
  CHECK_EQ(r.c.fault(), Fault::NONE);  // burn-back is normal
  CHECK(r.c.outputs().welder);
  r.advance(1);
  CHECK_EQ(r.c.fault(), Fault::ARC_STUCK);
  CHECK(!r.c.outputs().welder);
  r.advance(5000);
  CHECK(!r.c.outputs().welder);  // until somebody resets it
  r.in.current_da = 0;
  r.advance(1);
  CHECK_STR(r.cmd("RESET"), "OK RESET");
  CHECK(r.c.outputs().welder);
}

TEST(welded_trigger_relay_takes_the_welder_mains_away) {
  Rig r;
  r.weld();
  r.auto_relays = false;
  r.cmd("TRIG 0");  // K1 stays pulled in
  r.advance(50);
  CHECK_EQ(r.c.fault(), Fault::INTERLOCK);
  CHECK(!r.c.outputs().welder);
}

TEST(welder_settings) {
  Rig r;
  CHECK_STR(r.cmd("SET 4800 6200"), "ERR SET NOT_ARMED");
  r.cmd("ARM");
  CHECK_STR(r.cmd("SET 4800 6200"), "OK SET 4800 6200");
  CHECK_EQ(r.c.outputs().feed_mv, 4800);
  CHECK_EQ(r.c.outputs().volt_mv, 6200);
  CHECK_STR(r.cmd("SET 10001 0"), "ERR SET RANGE");
  CHECK_STR(r.cmd("SET -1 0"), "ERR SET RANGE");
  CHECK_STR(r.cmd("SET 1"), "ERR SET ARGS");
  CHECK_STR(r.cmd("SET a b"), "ERR SET ARGS");
  CHECK_EQ(r.c.outputs().feed_mv, 4800);
  r.cmd("DISARM");
  CHECK_EQ(r.c.outputs().feed_mv, 0);
  r.cmd("ARM");
  CHECK_EQ(r.c.outputs().feed_mv, 0);  // not remembered
  r.cmd("SET 100 100");
  r.advance(301);  // any fault clears it too
  CHECK_EQ(r.c.outputs().volt_mv, 0);
}

// ---------------------------------------------------------------- CFG ---
TEST(cfg_get_set_errors) {
  Rig r;
  CHECK_STR(r.cmd("CFG arc_on_da"), "OK CFG arc_on_da 100");
  CHECK_STR(r.cmd("CFG arc_start_ms"), "OK CFG arc_start_ms 3000");
  CHECK_STR(r.cmd("CFG arc_lost_ms"), "OK CFG arc_lost_ms 200");
  CHECK_STR(r.cmd("CFG hb_ms"), "OK CFG hb_ms 300");
  CHECK_STR(r.cmd("CFG sense_gap_ms"), "OK CFG sense_gap_ms 50");
  CHECK_STR(r.cmd("CFG gas_required"), "OK CFG gas_required 0");
  CHECK_STR(r.cmd("CFG relay_fb"), "OK CFG relay_fb 1");
  CHECK_STR(r.cmd("CFG arc_on_da 150"), "OK CFG arc_on_da 150");
  CHECK_EQ(r.c.config().arc_on_da, 150);
  CHECK_STR(r.cmd("CFG nope 1"), "ERR CFG BAD_KEY");
  CHECK_STR(r.cmd("CFG hb_ms 49"), "ERR CFG RANGE");
  CHECK_STR(r.cmd("CFG hb_ms 2001"), "ERR CFG RANGE");
  CHECK_STR(r.cmd("CFG sense_gap_ms 19"), "ERR CFG RANGE");  // < relay release
  CHECK_STR(r.cmd("CFG gas_required 2"), "ERR CFG RANGE");
  CHECK_STR(r.cmd("CFG hb_ms -5"), "ERR CFG RANGE");
  CHECK_STR(r.cmd("CFG hb_ms 1e3"), "ERR CFG ARGS");
  CHECK_STR(r.cmd("CFG hb_ms 9999999999"), "ERR CFG ARGS");  // 10 digits
  CHECK_STR(r.cmd("CFG"), "ERR CFG ARGS");
  CHECK_STR(r.cmd("CFG hb_ms 300 9"), "ERR CFG ARGS");
  r.cmd("ARM");
  CHECK_STR(r.cmd("CFG hb_ms 500"), "ERR CFG BUSY");  // never mid-process
  CHECK_STR(r.cmd("CFG hb_ms"), "OK CFG hb_ms 300");  // reading is fine
}

// ---------------------------------------------------- parser robustness --
TEST(parser_crlf_and_framing) {
  Rig r;
  CHECK_STR(r.feed("HELLO\r\n"), std::string("OK HELLO openweld-wis ") + wis::kFwVersion + " proto=2");
  CHECK_STR(r.feed("STATUS\n").substr(0, 9), "OK STATUS");
  CHECK_STR(r.feed("ARM\r\nDISARM\n"), "OK ARM|OK DISARM");
  CHECK_STR(r.feed("\r\n\n\r\n"), "");  // blank lines are ignored
  CHECK_STR(r.feed("AR"), "");          // partial line: nothing yet
  CHECK_STR(r.feed("M\n"), "OK ARM");
  CHECK_STR(r.feed("HB 12\n"), "");     // heartbeat: no reply
  CHECK_STR(r.feed("HB\n"), "");        // seq optional
}

TEST(parser_garbage_and_args) {
  Rig r;
  CHECK_STR(r.cmd("FOO"), "ERR UNKNOWN");
  CHECK_STR(r.cmd("arm"), "OK ARM");  // command word is case-insensitive
  CHECK_STR(r.cmd("  DISARM   "), "OK DISARM");
  CHECK_STR(r.cmd("TRIG\t0"), "OK TRIG 0");
  CHECK_STR(r.cmd("TRIG"), "ERR TRIG ARGS");
  CHECK_STR(r.cmd("TRIG 2"), "ERR TRIG ARGS");
  CHECK_STR(r.cmd("TRIG 1 1"), "ERR TRIG ARGS");
  CHECK_STR(r.cmd("TRIG 01"), "ERR TRIG ARGS");
  CHECK_STR(r.cmd("SENSE on"), "ERR SENSE ARGS");
  CHECK_STR(r.cmd("STATUS now"), "ERR STATUS ARGS");
  CHECK_STR(r.cmd("HB -1"), "ERR HB ARGS");
  CHECK_STR(r.cmd("ARM a b c d e f g"), "ERR ARM ARGS");
  CHECK_STR(r.cmd("\x01\x02garbage"), "ERR UNKNOWN");
  CHECK_STR(r.cmd("ST\x7f" "ATUS"), "ERR UNKNOWN");
  CHECK_STR(r.cmd("\xff\xfe"), "ERR UNKNOWN");
  CHECK_STR(r.cmd("OK STATUS"), "ERR UNKNOWN");  // an echoed reply is not a command
  CHECK_EQ(r.c.fault(), Fault::NONE);
  CHECK(r.all_off());
}

TEST(parser_overlong_lines) {
  Rig r;
  const std::string exactly80(80, 'A');
  CHECK_STR(r.feed(exactly80 + "\n"), "ERR UNKNOWN");  // fits, but unknown
  const std::string long81(81, 'A');
  CHECK_STR(r.feed(long81 + "\n"), "ERR TOOLONG");
  // A huge line (a stuck sender) gives exactly one TOOLONG and no crash...
  CHECK_STR(r.feed(std::string(5000, 'X') + "\n"), "ERR TOOLONG");
  // ... and the next line is parsed normally.
  CHECK_STR(r.feed("ARM\n"), "OK ARM");
  // An overlong "TRIG 1" padded with spaces must not trigger.
  CHECK_STR(r.feed("TRIG 1" + std::string(100, ' ') + "\n"), "ERR TOOLONG");
  CHECK(!r.c.outputs().trigger);
  // Direct handle_line() with an overlong string is also rejected.
  CHECK_STR(r.cmd(std::string(81, 'B')), "ERR TOOLONG");
  // Embedded NUL ends the C string handed over by the reader: "AR" -> unknown.
  CHECK_STR(r.feed(std::string("AR\0M\n", 5)), "ERR UNKNOWN");
  // Random byte soup never enables anything.
  std::mt19937 rng(42);
  std::string soup;
  for (int k = 0; k < 20000; ++k) soup.push_back(static_cast<char>(rng() & 0xFF));
  r.feed(soup + "\n");
  CHECK(!r.c.outputs().trigger);
}

// ------------------------------------------------------ events & queue ---
TEST(event_queue_overflow_drops_oldest) {
  Rig r;
  for (int k = 0; k < 20; ++k) {  // 20 changes without draining
    r.in.door_closed = !r.in.door_closed;
    r.c.step(r.t, r.in);
  }
  char e[wis::kEvLen];
  int n = 0;
  std::string first;
  while (r.c.pop_event(e, sizeof e)) {
    if (n == 0) first = e;
    ++n;
  }
  CHECK_EQ(n, static_cast<int>(wis::kEvQueue));
  CHECK_EQ(r.c.events_dropped(), 4u);
  CHECK(r.cmd("DIAG").find("evdrop=4") != std::string::npos);
  CHECK_STR(first, "EV DOOR 0");  // 5th change (index 4) is the oldest kept
}

TEST(arc_events) {
  Rig r;
  r.weld();
  CHECK(r.saw("EV ARC 1"));
  r.ev.clear();
  r.cmd("TRIG 0");
  r.in.current_da = 0;
  r.advance(1);
  CHECK(r.saw("EV ARC 0"));
}

// ------------------------------------------------------- clock wrap-around --
TEST(millis_wraparound_full_weld) {
  Rig r(0xFFFFFFFFu - 1500u);  // 1.5 s before the uint32 wrap
  r.cmd("ARM");
  r.sense_on_settled();
  r.in.touch_raw = true;
  r.advance(3);
  CHECK(r.saw("EV TOUCH 1"));
  r.cmd("SENSE 0");
  r.advance_hb(100);
  CHECK_STR(r.cmd("TRIG 1"), "OK TRIG 1");
  r.in.current_da = 1100;
  r.advance_hb(3000);  // crosses the wrap mid-weld
  CHECK(r.t < 5000u);  // wrapped
  CHECK_EQ(r.c.fault(), Fault::NONE);
  CHECK_EQ(r.c.state(), State::ARC);
  r.in.current_da = 0;
  r.advance(202);
  CHECK_EQ(r.c.fault(), Fault::ARC_LOST);
}

TEST(long_uptime_old_timestamps_do_not_block) {
  // After ~49.7 days a naive "now - t_off < 50" could become true again.
  Rig r(1000);
  r.cmd("SENSE 1");
  r.cmd("SENSE 0");
  // Run for 2^32 + 30 ms with coarse steps (1e6 ms each), i.e. land on a
  // time that is only 30 ms after the old SENSE 0 modulo 2^32. Without the
  // kLongAgoMs clamp, TRIG 1 would be refused with SENSE_GAP here.
  for (int k = 0; k < 4294; ++k) {
    r.t += 1000000u;
    r.c.step(r.t, r.in);
  }
  r.t = 1030u;  // 967 326 ms after the last step (wraps)
  r.c.step(r.t, r.in);
  r.cmd("ARM");
  CHECK_STR(r.cmd("TRIG 1"), "OK TRIG 1");
}

// ------------------------------------------------------- analog scaling --
// Expected codes from first principles: code = V_pin / 3.3 V * 4095, with
// V_pin = 0.6 * V_sensor (10k/15k divider).
static uint32_t code_of(double v_sensor) {
  return static_cast<uint32_t>(v_sensor * 0.6 / 3.3 * 4095.0 + 0.5);
}

TEST(hall_scaling_ratiometric) {
  {  // default: 400 A sensor, 3.75 mV/A. 300 A = 2.5 + 1.125 V
    wis::HallScale d;
    int32_t a = 0;
    CHECK(wis::hall_current_da(code_of(3.625) * 16, code_of(5.0) * 16, 16, d, &a));
    CHECK(a >= 2990 && a <= 3010);
    CHECK_EQ(d.vnom_over_s_da, wis::Config{}.hall_da);
  }
  wis::HallScale hs;
  hs.vnom_over_s_da = 5000;  // 200 A sensor, 10 mV/A: easier numbers for the rest
  int32_t da = -1;
  const uint32_t n = 16;
  // 0 A at 5.00 V supply: output 2.50 V (codes 1861 / 3723 round independently,
  // so +-1 dA is the quantisation limit of this check)
  CHECK(wis::hall_current_da(code_of(2.5) * n, code_of(5.0) * n, n, hs, &da));
  CHECK(da >= -1 && da <= 1);
  // +120 A: 2.5 V + 120 A * 10 mV/A = 3.70 V  ->  1200 dA (+-2 dA quantisation)
  CHECK(wis::hall_current_da(code_of(3.7) * n, code_of(5.0) * n, n, hs, &da));
  CHECK(da >= 1198 && da <= 1202);
  // -80 A (clamp reversed): 1.70 V
  CHECK(wis::hall_current_da(code_of(1.7) * n, code_of(5.0) * n, n, hs, &da));
  CHECK(da >= -802 && da <= -798);
  // Ratiometric: supply sags to 4.75 V, sensor scales with it -> same current.
  const double vs = 4.75;
  CHECK(wis::hall_current_da(code_of(vs / 2 + 1.2 * vs / 5) * n, code_of(vs) * n, n, hs, &da));
  CHECK(da >= 1198 && da <= 1202);
  // One LSB at the output is 1.343 dA (0.134 A): 1 LSB -> 1 dA, 3 LSB -> 4 dA.
  const uint32_t sup = 3723 * n, mid = sup / 2;
  CHECK(wis::hall_current_da(mid + n, sup, n, hs, &da));
  CHECK_EQ(da, 1);
  CHECK(wis::hall_current_da(mid + 3 * n, sup, n, hs, &da));
  CHECK_EQ(da, 4);
  // Implausible: supply missing / too high, output stuck at a rail.
  CHECK(!wis::hall_current_da(code_of(2.5) * n, code_of(3.5) * n, n, hs, &da));
  CHECK_EQ(da, 0);
  CHECK(!wis::hall_current_da(code_of(2.5) * n, 4095 * n, n, hs, &da));
  CHECK(!wis::hall_current_da(0, code_of(5.0) * n, n, hs, &da));
  CHECK(!wis::hall_current_da(code_of(4.9) * n, code_of(5.0) * n, n, hs, &da));
  CHECK(!wis::hall_current_da(1, 1, 0, hs, &da));
  // Full scale +-200 A (0.5 / 4.5 V) is still valid.
  CHECK(wis::hall_current_da(code_of(4.5) * n, code_of(5.0) * n, n, hs, &da));
  CHECK(da >= 1997 && da <= 2003);
  CHECK(wis::hall_current_da(code_of(0.5) * n, code_of(5.0) * n, n, hs, &da));
  CHECK(da >= -2003 && da <= -1997);
}

TEST(arc_voltage_scaling) {
  CHECK_EQ(wis::arc_voltage_dv(0, 4), 0);
  CHECK_EQ(wis::arc_voltage_dv(code_of(5.0) * 4, 4), 1000);  // 5 V out = 100.0 V
  const int32_t v = wis::arc_voltage_dv(code_of(0.6) * 4, 4);  // 12.0 V arc
  CHECK(v >= 119 && v <= 121);
  CHECK_EQ(wis::arc_voltage_dv(123, 0), 0);
}

// ---------------------------------------------------------------- fuzz ---
// 10 000 random sequences of commands, input changes and time jumps, with a
// plausible welder model and relays that sometimes lag or stick. After every
// single call the safety invariants are asserted.
TEST(fuzz_invariants_10k_sequences) {
  uint32_t seed = 20261220u;
  if (const char* s = std::getenv("WIS_FUZZ_SEED")) seed = static_cast<uint32_t>(std::strtoul(s, nullptr, 10));
  std::mt19937 rng(seed);
  auto chance = [&rng](int pct) { return static_cast<int>(rng() % 100u) < pct; };
  auto pick = [&rng](int n) { return static_cast<int>(rng() % static_cast<uint32_t>(n)); };

  const char* cmds[] = {"ARM",      "ARM",     "TRIG 1",  "TRIG 1",   "HB 2",     "RESET",
                        "ARM",      "DISARM",  "SENSE 1", "SENSE 0",  "TRIG 1",   "TRIG 0",
                        "HB 1",     "HB",      "STATUS",  "RESET",    "DIAG",     "HELLO",
                        "TRIG 1 x", "SENSE",   "garbage", "CFG hb_ms 200", "CFG gas_required 1",
                        "CFG gas_required 1",  "CFG gas_required 0", "CFG relay_fb 0", "CFG relay_fb 1",
                        "CFG sense_gap_ms 20", "CFG sense_gap_ms 50", "CFG arc_lost_ms 10",
                        "CFG arc_start_ms 100", "CFG fume_required 1", "CFG fume_required 0",
                        "CFG burnback_ms 100", "SET 5000 5000", "SET 0 0", "\x03\x04"};
  const int ncmds = static_cast<int>(sizeof cmds / sizeof cmds[0]);

  long checks_before = g_checks;
  long steps_trigger_on = 0, steps_sense_on = 0, invariant_failures = 0;
  std::map<std::string, long> faults_seen;
  const int kSequences = 10000;

  for (int seq = 0; seq < kSequences; ++seq) {
    wis::Core c;
    wis::Inputs in = Rig::healthy();
    uint32_t t = rng();  // random epoch: also exercises wrap-around
    {
      char r[wis::kMaxResp];
      c.handle_line("CFG welder_ready_ms 0", t, r, sizeof r);
    }
    const bool welder_works = chance(60);
    int k1_lag = pick(25), k2_lag = pick(25);  // relay operate delays (ms)
    bool k1_stuck = chance(2), k2_stuck = chance(2);
    uint32_t k1_change_at = t, k2_change_at = t;
    bool k1_cmd_prev = false, k2_cmd_prev = false;
    // Harness view of break-before-make.
    uint32_t trig_off_at = t - 100000u, sense_off_at = t - 100000u;
    bool prev_trig = false, prev_sense = false;

    auto check = [&](const char* where) {
      const wis::Outputs& o = c.outputs();
      const wis::Config& cfg = c.config();
      bool ok = true;
      ok &= !(o.trigger && o.sense);
      if (o.trigger) {
        ok &= in.estop_ok && in.key_live && in.door_closed && c.armed() &&
              c.fault() == Fault::NONE && (!cfg.gas_required || in.gas_ok) &&
              in.trip_ok && in.motion_ok && (!cfg.fume_required || in.fume_ok) && o.welder && o.fan;
      }
      ok &= !(o.unlock && (o.trigger || o.sense || c.armed()));
      if (c.fault() == Fault::ARC_STUCK || c.fault() == Fault::INTERLOCK || !in.estop_ok) ok &= !o.welder;
      if (!c.armed()) ok &= o.feed_mv == 0 && o.volt_mv == 0;
      if (c.fault() != Fault::NONE) ok &= !o.trigger && !o.sense;
      ok &= (o.trigger == c.trigger_requested());  // gate never had to intervene
      ok &= (o.sense == c.sense_requested());
      if (o.trigger && !prev_trig) ok &= (t - sense_off_at) >= static_cast<uint32_t>(cfg.sense_gap_ms);
      if (o.sense && !prev_sense) ok &= (t - trig_off_at) >= static_cast<uint32_t>(cfg.sense_gap_ms);
      if (!o.trigger && prev_trig) trig_off_at = t;
      if (!o.sense && prev_sense) sense_off_at = t;
      prev_trig = o.trigger;
      prev_sense = o.sense;
      ++g_checks;
      if (!ok) {
        ++g_failures;
        if (++invariant_failures < 5)
          std::cout << "  FAIL [fuzz] invariant broken at " << where << " seed=" << seed
                    << " seq=" << seq << " state=" << c.state() << " fault=" << c.fault()
                    << "\n";
      }
    };

    // Relay model: feedback follows the coil after a lag, unless stuck.
    auto relay_model = [&]() {
      const bool k1_cmd = c.outputs().trigger, k2_cmd = c.outputs().sense;
      if (k1_cmd != k1_cmd_prev) { k1_cmd_prev = k1_cmd; k1_change_at = t; }
      if (k2_cmd != k2_cmd_prev) { k2_cmd_prev = k2_cmd; k2_change_at = t; }
      if (!k1_stuck && t - k1_change_at >= static_cast<uint32_t>(k1_lag)) in.k1_released = !k1_cmd;
      if (!k2_stuck && t - k2_change_at >= static_cast<uint32_t>(k2_lag)) in.k2_released = !k2_cmd;
    };
    // Welder model: current follows the trigger when the arc can strike.
    auto welder_model = [&]() {
      if (c.outputs().trigger && welder_works) in.current_da = 1100 + pick(200);
      else in.current_da = pick(11) - 5;
      if (chance(1)) in.current_da = pick(5001) - 2500;  // spike / noise
    };

    for (int op = 0; op < 40; ++op) {
      const int what = pick(100);
      if (what < 45) {  // a command
        const char* line = cmds[pick(ncmds)];
        char resp[wis::kMaxResp];
        c.handle_line(line, t, resp, sizeof resp);
        check(line);
      } else if (what < 75) {  // an input change
        switch (pick(11)) {
          case 0: in.estop_ok = chance(80); break;
          case 1: in.key_live = chance(75); break;
          case 2: in.door_closed = chance(85); break;
          case 3: in.gas_ok = chance(70); break;
          case 4: in.touch_raw = chance(50); break;
          case 5: in.current_valid = chance(95); break;
          case 6: k1_stuck = chance(3); break;
          case 7: k2_stuck = chance(3); break;
          case 8: in.trip_ok = chance(96); break;
          case 9: in.motion_ok = chance(95); break;
          default: in.fume_ok = chance(50); break;
        }
        c.step(t, in);
        check("input");
      } else {  // time passes, stepping each ms (occasionally a long gap)
        const int ms = chance(3) ? 100 + pick(400) : pick(60);
        for (int k = 0; k < ms; ++k) {
          ++t;
          relay_model();
          welder_model();
          c.step(t, in);
          check("step");
          steps_trigger_on += c.outputs().trigger ? 1 : 0;
          steps_sense_on += c.outputs().sense ? 1 : 0;
        }
      }
      if (c.fault() != Fault::NONE) faults_seen[wis::fault_name(c.fault())]++;
      char e[wis::kEvLen];
      while (c.pop_event(e, sizeof e)) {
      }
    }
  }
  std::cout << "  fuzz: seed=" << seed << " sequences=" << kSequences
            << " invariant checks=" << (g_checks - checks_before)
            << " ms with trigger on=" << steps_trigger_on << " ms with sense on=" << steps_sense_on
            << "\n  fuzz: faults seen:";
  for (const auto& kv : faults_seen) std::cout << " " << kv.first;
  std::cout << "\n";
  // Coverage: the fuzz must actually reach the interesting states.
  CHECK(steps_trigger_on > 10000);
  CHECK(steps_sense_on > 10000);
  for (const char* f : {"ESTOP", "HB_TIMEOUT", "NO_ARC", "ARC_LOST", "DOOR", "GAS", "INTERLOCK", "KEY", "TRIP", "MOTION", "FUME", "ARC_STUCK"})
    CHECK(faults_seen.count(f) == 1);
  CHECK_EQ(invariant_failures, 0L);
}

// ------------------------------------------------------------------ main --
int main() {
  int failed_tests = 0;
  for (const TestCase& tc : registry()) {
    g_current_test = tc.name;
    const int before = g_failures;
    tc.fn();
    const bool ok = g_failures == before;
    if (!ok) ++failed_tests;
    std::cout << (ok ? "[ OK ] " : "[FAIL] ") << tc.name << "\n";
  }
  std::cout << "\n" << registry().size() << " tests, " << g_checks << " checks, " << g_failures
            << " failed checks, " << failed_tests << " failed tests\n";
  return g_failures == 0 ? 0 : 1;
}

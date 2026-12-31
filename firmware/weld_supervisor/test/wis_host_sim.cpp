// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 OpenWeld contributors
//
// wis_host_sim.cpp - run the REAL supervisor core on a PC over stdin/stdout.
//
// The Python client tests (tests/test_supervisor_client.py) spawn this program
// and talk to it exactly as they would talk to the Pico over USB serial, so
// the client is tested end-to-end against the firmware logic, not a copy.
//
// Protocol lines (anything not starting with '@') are fed byte by byte into
// Core::feed(), just like the sketch does. Replies and "EV ..." events are
// printed one per line. Simulated time only moves when told to, so tests are
// deterministic. Test-control lines:
//
//   @T +<ms>         advance time by <ms>, stepping the core every 1 ms
//   @T <abs_ms>      advance to an absolute time (never backwards)
//   @IN k=v ...      set inputs. keys: estop door gas fume trip motion touch iok (0/1),
//                    key (DRY|LIVE|0|1), k1fb k2fb (1 = relay released),
//                    i (deciamps), v (decivolts)
//   @RELAYS auto|manual   auto: K1/K2 feedback follows the coils (default)
//   @OUT             print "@OUT trig=.. sense=.. green=.. amber=.. blue=..
//                    red=.. welder=.. fan=.. unlock=.. feed=.. volt=.. t=.."
//   @QUIT            exit
//
// Start-up state: t = 1000 ms, healthy cell with the key in DRY.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <sstream>
#include <string>

#include "../src/wis_core.h"

namespace {

wis::Core g_core;
wis::Inputs g_in;
uint32_t g_t = 1000;
bool g_auto_relays = true;

void print_line(const char* s) {
  std::fputs(s, stdout);
  std::fputc('\n', stdout);
}

void drain_events() {
  char e[wis::kEvLen];
  while (g_core.pop_event(e, sizeof e)) print_line(e);
}

void sync_relays() {
  if (!g_auto_relays) return;
  g_in.k1_released = !g_core.outputs().trigger;
  g_in.k2_released = !g_core.outputs().sense;
}

void step_now() {
  g_core.step(g_t, g_in);
  sync_relays();
  drain_events();
}

void advance_to(uint32_t target) {
  while (g_t != target) {
    ++g_t;
    step_now();
  }
}

bool parse_bool(const std::string& v, bool* out) {
  if (v == "1") { *out = true; return true; }
  if (v == "0") { *out = false; return true; }
  return false;
}

bool set_input(const std::string& kv) {
  const auto eq = kv.find('=');
  if (eq == std::string::npos) return false;
  const std::string k = kv.substr(0, eq), v = kv.substr(eq + 1);
  if (k == "key") {
    if (v == "LIVE" || v == "1") g_in.key_live = true;
    else if (v == "DRY" || v == "0") g_in.key_live = false;
    else return false;
    return true;
  }
  if (k == "i" || k == "v") {
    char* end = nullptr;
    const long n = std::strtol(v.c_str(), &end, 10);
    if (end == v.c_str() || *end != '\0') return false;
    (k == "i" ? g_in.current_da : g_in.voltage_dv) = static_cast<int32_t>(n);
    return true;
  }
  bool* target = nullptr;
  if (k == "estop") target = &g_in.estop_ok;
  else if (k == "door") target = &g_in.door_closed;
  else if (k == "gas") target = &g_in.gas_ok;
  else if (k == "fume") target = &g_in.fume_ok;
  else if (k == "trip") target = &g_in.trip_ok;
  else if (k == "motion") target = &g_in.motion_ok;
  else if (k == "touch") target = &g_in.touch_raw;
  else if (k == "iok") target = &g_in.current_valid;
  else if (k == "k1fb") target = &g_in.k1_released;
  else if (k == "k2fb") target = &g_in.k2_released;
  return target != nullptr && parse_bool(v, target);
}

void control(const std::string& line) {
  std::istringstream ss(line);
  std::string cmd;
  ss >> cmd;
  if (cmd == "@T") {
    std::string arg;
    ss >> arg;
    if (arg.empty()) { print_line(("@ERR " + line).c_str()); return; }
    const bool rel = arg[0] == '+';
    const unsigned long n = std::strtoul(arg.c_str() + (rel ? 1 : 0), nullptr, 10);
    const uint32_t target = rel ? g_t + static_cast<uint32_t>(n) : static_cast<uint32_t>(n);
    if (!rel && target < g_t) { print_line(("@ERR backwards " + line).c_str()); return; }
    advance_to(target);
  } else if (cmd == "@IN") {
    std::string kv;
    while (ss >> kv) {
      if (!set_input(kv)) { print_line(("@ERR " + kv).c_str()); return; }
    }
    step_now();
  } else if (cmd == "@RELAYS") {
    std::string mode;
    ss >> mode;
    g_auto_relays = (mode != "manual");
    step_now();
  } else if (cmd == "@OUT") {
    const wis::Outputs& o = g_core.outputs();
    char buf[200];
    std::snprintf(buf, sizeof buf,
                  "@OUT trig=%d sense=%d green=%d amber=%d blue=%d red=%d welder=%d "
                  "fan=%d unlock=%d feed=%ld volt=%ld t=%lu",
                  o.trigger, o.sense, o.lamp_green, o.lamp_amber, o.lamp_blue, o.lamp_red,
                  o.welder, o.fan, o.unlock, static_cast<long>(o.feed_mv),
                  static_cast<long>(o.volt_mv), static_cast<unsigned long>(g_t));
    print_line(buf);
  } else if (cmd == "@QUIT") {
    std::fflush(stdout);
    std::exit(0);
  } else {
    print_line(("@ERR " + line).c_str());
  }
}

}  // namespace

int main() {
  // Healthy cell, key in DRY (the safe default), sense relay open.
  g_in.estop_ok = true;
  g_in.key_live = false;
  g_in.door_closed = true;
  g_in.gas_ok = true;
  g_in.fume_ok = true;
  g_in.trip_ok = true;
  g_in.motion_ok = true;
  g_in.touch_raw = true;
  g_in.k1_released = true;
  g_in.k2_released = true;
  g_in.current_valid = true;
  step_now();

  std::string line;
  char resp[wis::kMaxResp];
  while (std::getline(std::cin, line)) {
    if (!line.empty() && line[0] == '@') {
      control(line);
    } else {
      // Feed exactly what the host sent (getline removed the '\n').
      for (char c : line) {
        if (g_core.feed(c, g_t, resp, sizeof resp)) print_line(resp);
      }
      if (g_core.feed('\n', g_t, resp, sizeof resp)) print_line(resp);
      sync_relays();
      drain_events();
    }
    std::fflush(stdout);
  }
  return 0;
}

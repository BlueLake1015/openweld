// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 OpenWeld contributors
//
// wis_core.cpp - Weld I/O Supervisor logic. See wis_core.h for the philosophy
// and firmware/weld_supervisor/PROTOCOL.md for the host protocol.
//
// Reading guide (top to bottom):
//   1. names / small helpers
//   2. LineReader            bytes -> lines (CR LF tolerant, overlong-safe)
//   3. Core::step            inputs + time -> faults, events, outputs
//   4. Core::handle_line     host command -> reply
//   5. update_outputs        the final, independent output gate
#include "wis_core.h"

#include <cstdio>
#include <cstring>

namespace wis {

// ------------------------------------------------------------- 1. helpers --
const char* state_name(State s) {
  switch (s) {
    case State::IDLE: return "IDLE";
    case State::ARMED: return "ARMED";
    case State::SENSE: return "SENSE";
    case State::ARC: return "ARC";
    case State::FAULT: return "FAULT";
  }
  return "?";
}

const char* fault_name(Fault f) {
  switch (f) {
    case Fault::NONE: return "NONE";
    case Fault::ESTOP: return "ESTOP";
    case Fault::HB_TIMEOUT: return "HB_TIMEOUT";
    case Fault::NO_ARC: return "NO_ARC";
    case Fault::ARC_LOST: return "ARC_LOST";
    case Fault::DOOR: return "DOOR";
    case Fault::GAS: return "GAS";
    case Fault::INTERLOCK: return "INTERLOCK";
    case Fault::KEY: return "KEY";
    case Fault::TRIP: return "TRIP";
    case Fault::MOTION: return "MOTION";
    case Fault::FUME: return "FUME";
    case Fault::STUBBED: return "STUBBED";
    case Fault::ARC_STUCK: return "ARC_STUCK";
  }
  return "?";
}

namespace {

int32_t iabs(int32_t v) {
  if (v == INT32_MIN) return INT32_MAX;  // -INT32_MIN would overflow
  return v < 0 ? -v : v;
}

// Strict decimal integer: optional '-', 1..9 digits, nothing else. Nine digits
// cannot overflow int32, so no overflow checks are needed.
bool parse_int(const char* s, int32_t* out) {
  bool neg = false;
  if (*s == '-') { neg = true; ++s; }
  int32_t v = 0;
  int digits = 0;
  for (; *s; ++s) {
    if (*s < '0' || *s > '9' || ++digits > 9) return false;
    v = v * 10 + (*s - '0');
  }
  if (digits == 0) return false;
  *out = neg ? -v : v;
  return true;
}

bool is_uint(const char* s) {
  int32_t v = 0;
  return *s != '-' && parse_int(s, &v);
}

void reply(char* resp, std::size_t n, const char* text) {
  std::snprintf(resp, n, "%s", text);
}

void reply2(char* resp, std::size_t n, const char* a, const char* b) {
  std::snprintf(resp, n, "%s %s", a, b);
}

// CFG table: one row per tunable, with the range that keeps the cell safe.
struct CfgRow {
  const char* name;
  int32_t Config::*field;
  int32_t lo, hi;
};
const CfgRow kCfgTable[] = {
    {"arc_on_da", &Config::arc_on_da, 10, 2000},        // 1 A .. 200 A
    {"arc_start_ms", &Config::arc_start_ms, 100, 10000},
    {"arc_lost_ms", &Config::arc_lost_ms, 10, 2000},
    {"hb_ms", &Config::hb_ms, 50, 2000},
    // >= 20 ms: a force-guided relay needs ~10-20 ms to release.
    {"sense_gap_ms", &Config::sense_gap_ms, 20, 1000},
    {"gas_required", &Config::gas_required, 0, 1},
    {"relay_fb", &Config::relay_fb, 0, 1},
    {"fume_required", &Config::fume_required, 0, 1},
    {"welder_ready_ms", &Config::welder_ready_ms, 0, 60000},
    {"burnback_ms", &Config::burnback_ms, 100, 5000},
    {"stub_dv", &Config::stub_dv, 0, 200},
    {"stub_ms", &Config::stub_ms, 50, 2000},
    {"fan_run_ms", &Config::fan_run_ms, 0, 600000},
    {"unlock_ms", &Config::unlock_ms, 0, 600000},
    {"hall_da", &Config::hall_da, 1000, 60000},
};

}  // namespace

// ---------------------------------------------------------- 2. LineReader --
LineReader::Result LineReader::feed(char c) {
  if (c == '\r') return Result::NONE;  // CR LF and bare LF are both fine
  if (c == '\n') {
    if (overflow_) {  // end of an overlong line: report it once, start fresh
      reset();
      return Result::TOO_LONG;
    }
    buf_[len_] = '\0';
    len_ = 0;  // buf_ stays valid until the next feed()
    return Result::LINE;
  }
  if (overflow_) return Result::NONE;  // discard the rest of an overlong line
  if (len_ >= kMaxLine) {
    overflow_ = true;
    return Result::NONE;
  }
  buf_[len_++] = c;
  return Result::NONE;
}

void LineReader::reset() {
  len_ = 0;
  overflow_ = false;
  buf_[0] = '\0';
}

// ---------------------------------------------------------------- 3. Core --
State Core::state() const {
  // Priority matters: a latched fault hides everything else, and SENSE/ARC
  // describe what a relay is doing right now.
  if (fault_ != Fault::NONE) return State::FAULT;
  if (trig_) return State::ARC;
  if (sense_) return State::SENSE;
  if (armed_) return State::ARMED;
  return State::IDLE;
}

bool Core::touch_reported() const {
  // touch=0 ("clear, circuit proven") is only possible while K2 is closed and
  // settled AND the opto LED is lit. Sense off, settling, an open wire or a
  // real contact all read 1. The host must see 0 before every search.
  if (!sense_ || since(sense_on_since_) < kSenseSettleMs) return true;
  return touch_stable_;
}

void Core::init_once(uint32_t now) {
  if (started_) return;
  started_ = true;
  now_ = now;
  last_cmd_ = now;
  // Pretend both relays were released "long ago" so the break-before-make gap
  // does not block the very first command after power-up.
  trig_off_since_ = now - kLongAgoMs;
  sense_off_since_ = now - kLongAgoMs;
}

void Core::emit(const char* kind, const char* value) {
  if (ev_count_ == kEvQueue) {  // full: drop the oldest, count it (DIAG)
    ev_head_ = (ev_head_ + 1) % kEvQueue;
    --ev_count_;
    ++ev_dropped_;
  }
  const std::size_t idx = (ev_head_ + ev_count_) % kEvQueue;
  std::snprintf(ev_[idx], kEvLen, "EV %s %s", kind, value);
  ++ev_count_;
}

bool Core::pop_event(char* out, std::size_t out_len) {
  if (ev_count_ == 0) return false;
  std::snprintf(out, out_len, "%s", ev_[ev_head_]);
  ev_head_ = (ev_head_ + 1) % kEvQueue;
  --ev_count_;
  return true;
}

void Core::set_trigger(bool on) {
  if (on == trig_) return;
  trig_ = on;
  if (on) trig_on_since_ = now_;
  else trig_off_since_ = now_;
  // Every trigger edge starts a fresh arc supervision cycle.
  arc_established_ = false;
  arc_below_ = false;
  stub_low_ = false;
}

void Core::set_sense(bool on) {
  if (on == sense_) return;
  sense_ = on;
  if (on) {
    sense_on_since_ = now_;
    ev_touch_ = true;  // baseline "dark": first event after settling is TOUCH 0
  } else {
    sense_off_since_ = now_;
  }
}

void Core::track_feedback() {
  // Each force-guided NC aux contact must agree with its coil command:
  // "released" while commanded ON, or "energised" while commanded OFF, is a
  // mismatch (open coil chain, welded contact, broken wire). Called from
  // step() AND after every command, so the window starts at the command.
  const bool k1_bad = (in_.k1_released == trig_);
  const bool k2_bad = (in_.k2_released == sense_);
  if (!(cfg_.relay_fb && (k1_bad || k2_bad))) {
    fb_mismatch_ = false;
  } else if (!fb_mismatch_) {
    fb_mismatch_ = true;
    fb_mismatch_since_ = now_;
  }
}

void Core::latch(Fault f) {
  // A fault ALWAYS drops both relays and the armed flag, even if an earlier
  // fault is already latched. Only the first fault code is kept and reported.
  set_trigger(false);
  set_sense(false);
  armed_ = false;
  if (fault_ == Fault::NONE) {
    fault_ = f;
    emit("FAULT", fault_name(f));
  }
  update_outputs();
}

void Core::step(uint32_t now, const Inputs& in) {
  init_once(now);
  now_ = now;
  in_ = in;

  if (!ev_init_) {  // first call: take baselines silently
    ev_init_ = true;
    ev_estop_ = in.estop_ok;
    ev_key_ = in.key_live;
    ev_door_ = in.door_closed;
    touch_stable_ = touch_candidate_ = in.touch_raw;
    touch_candidate_since_ = now;
  }

  // (a) uint32 wrap guard: keep "off since" stamps no older than kLongAgoMs.
  if (!trig_ && since(trig_off_since_) > kLongAgoMs) trig_off_since_ = now - kLongAgoMs;
  if (!sense_ && since(sense_off_since_) > kLongAgoMs) sense_off_since_ = now - kLongAgoMs;

  // (b) touch debounce: accept a new value once stable for kTouchDebounceMs.
  if (in.touch_raw != touch_candidate_) {
    touch_candidate_ = in.touch_raw;
    touch_candidate_since_ = now;
  }
  if (touch_candidate_ != touch_stable_ &&
      since(touch_candidate_since_) >= kTouchDebounceMs) {
    touch_stable_ = touch_candidate_;
  }

  // (c) arc detection on the current magnitude (clamp orientation irrelevant).
  //     An implausible sensor reads "no arc", which faults an active weld.
  arc_ok_ = in.current_valid && iabs(in.current_da) >= cfg_.arc_on_da;
  if (trig_) {
    if (arc_ok_) {
      arc_established_ = true;
      arc_below_ = false;
    } else if (arc_established_ && !arc_below_) {
      arc_below_ = true;
      arc_below_since_ = now;
    }
  }

  //     Short circuits are normal in MIG and last a few ms. Current without
  //     voltage for much longer means the wire is stuck in the plate.
  const bool low = trig_ && cfg_.stub_dv > 0 && arc_ok_ && iabs(in.voltage_dv) < cfg_.stub_dv;
  if (low && !stub_low_) stub_since_ = now;
  stub_low_ = low;
  if (arc_ok_ || trig_) {
    had_arc_ = true;
    last_arc_ = now;
  } else if (had_arc_ && since(last_arc_) > kLongAgoMs) {
    had_arc_ = false;
  }

  // (d) relay feedback agreement (see track_feedback).
  track_feedback();

  // (e) input-change events, before the faults they may cause.
  bool key_changed = false;
  if (in.estop_ok != ev_estop_) {
    ev_estop_ = in.estop_ok;
    emit("ESTOP", in.estop_ok ? "1" : "0");
  }
  if (in.door_closed != ev_door_) {
    ev_door_ = in.door_closed;
    emit("DOOR", in.door_closed ? "1" : "0");
  }
  if (in.key_live != ev_key_) {
    ev_key_ = in.key_live;
    key_changed = true;
    emit("KEY", in.key_live ? "LIVE" : "DRY");
  }

  // (f) faults, highest priority first; only one is reported per step.
  if (fault_ == Fault::NONE) {
    Fault f = Fault::NONE;
    const uint32_t hb = static_cast<uint32_t>(cfg_.hb_ms);
    if (active() && !in.estop_ok) f = Fault::ESTOP;
    else if ((armed_ || trig_) && !in.door_closed) f = Fault::DOOR;
    else if ((armed_ || trig_) && !in.trip_ok) f = Fault::TRIP;
    else if (trig_ && !in.key_live) f = Fault::KEY;
    else if (trig_ && !in.motion_ok) f = Fault::MOTION;
    else if (trig_ && cfg_.gas_required && !in.gas_ok) f = Fault::GAS;
    else if (trig_ && cfg_.fume_required && !in.fume_ok) f = Fault::FUME;
    else if (active() && since(last_cmd_) > hb) f = Fault::HB_TIMEOUT;
    else if (trig_ && !arc_established_ &&
             since(trig_on_since_) >= static_cast<uint32_t>(cfg_.arc_start_ms))
      f = Fault::NO_ARC;
    else if (trig_ && arc_below_ &&
             since(arc_below_since_) > static_cast<uint32_t>(cfg_.arc_lost_ms))
      f = Fault::ARC_LOST;
    else if (stub_low_ && since(stub_since_) > static_cast<uint32_t>(cfg_.stub_ms))
      f = Fault::STUBBED;
    else if (!trig_ && arc_ok_ && since(trig_off_since_) > static_cast<uint32_t>(cfg_.burnback_ms))
      f = Fault::ARC_STUCK;
    else if (fb_mismatch_ && since(fb_mismatch_since_) >= kRelayFbMs)
      f = Fault::INTERLOCK;
    if (f != Fault::NONE) latch(f);
  }

  // (g) turning the key either way disarms: live welding always needs a
  //     deliberate ARM *after* the key is LIVE. With the trigger on, a key
  //     change is a fault (already caught in (f) when it goes DRY).
  if (key_changed) {
    if (trig_) latch(Fault::KEY);
    armed_ = false;
  }

  // (h) process events.
  if (arc_ok_ != ev_arc_) {
    ev_arc_ = arc_ok_;
    emit("ARC", arc_ok_ ? "1" : "0");
  }
  if (sense_ && since(sense_on_since_) >= kSenseSettleMs && touch_stable_ != ev_touch_) {
    ev_touch_ = touch_stable_;
    emit("TOUCH", touch_stable_ ? "1" : "0");
  }

  update_outputs();
}

// ------------------------------------------------------- 4. command parser --
bool Core::feed(char c, uint32_t now, char* resp, std::size_t resp_len) {
  switch (reader_.feed(c)) {
    case LineReader::Result::NONE:
      return false;
    case LineReader::Result::TOO_LONG:
      step(now, in_);  // keep timers honest; does NOT refresh the heartbeat
      reply(resp, resp_len, "ERR TOOLONG");
      return true;
    case LineReader::Result::LINE:
      return handle_line(reader_.line(), now, resp, resp_len);
  }
  return false;
}

bool Core::handle_line(const char* line, uint32_t now, char* resp, std::size_t n) {
  // Evaluate all timers at the command's timestamp first, so e.g. a heartbeat
  // that arrives 1 ms too late cannot rescue an expired watchdog.
  step(now, in_);
  if (n > 0) resp[0] = '\0';

  // Copy (bounded), map TAB to space, reject non-printable bytes.
  char buf[kMaxLine + 1];
  std::size_t len = 0;
  for (; line[len] != '\0'; ++len) {
    if (len >= kMaxLine) {
      reply(resp, n, "ERR TOOLONG");
      return true;
    }
    char c = line[len];
    if (c == '\t') c = ' ';
    if (c < 0x20 || c > 0x7E) {
      reply(resp, n, "ERR UNKNOWN");
      return true;
    }
    buf[len] = c;
  }
  buf[len] = '\0';

  // Split on spaces (runs of spaces allowed). Up to 4 tokens are kept; a 5th
  // makes ntok = 5 so every command rejects it as wrong arguments.
  char* tok[5] = {nullptr};
  int ntok = 0;
  for (char* p = buf; *p;) {
    while (*p == ' ') *p++ = '\0';
    if (!*p) break;
    if (ntok == 5) break;
    tok[ntok++] = p;
    while (*p && *p != ' ') ++p;
  }
  if (ntok == 0) return false;  // blank line: ignore silently

  for (char* p = tok[0]; *p; ++p)  // command word is case-insensitive
    if (*p >= 'a' && *p <= 'z') *p = static_cast<char>(*p - 'a' + 'A');
  const char* cmd = tok[0];
  auto is = [cmd](const char* name) { return std::strcmp(cmd, name) == 0; };
  const bool arg01 = ntok == 2 && (std::strcmp(tok[1], "0") == 0 ||
                                   std::strcmp(tok[1], "1") == 0);

  bool valid = true;  // well-formed known command -> refreshes the heartbeat
  bool has_reply = true;

  if (is("HELLO") && ntok == 1) {
    std::snprintf(resp, n, "OK HELLO openweld-wis %s proto=%d", kFwVersion, kProtoVersion);
  } else if (is("HB") && (ntok == 1 || (ntok == 2 && is_uint(tok[1])))) {
    has_reply = false;  // heartbeat: silence is the answer
  } else if (is("STATUS") && ntok == 1) {
    format_status(resp, n);
  } else if (is("DIAG") && ntok == 1) {
    cmd_diag(resp, n);
  } else if (is("ARM") && ntok == 1) {
    cmd_arm(resp, n);
  } else if (is("DISARM") && ntok == 1) {
    set_trigger(false);
    set_sense(false);
    armed_ = false;
    reply(resp, n, "OK DISARM");
  } else if (is("SET") && ntok == 3) {
    cmd_set(tok, ntok, resp, n);
  } else if (is("SENSE") && arg01) {
    cmd_sense(tok[1][0] == '1', resp, n);
  } else if (is("TRIG") && arg01) {
    cmd_trig(tok[1][0] == '1', resp, n);
  } else if (is("RESET") && ntok == 1) {
    cmd_reset(resp, n);
  } else if (is("CFG") && (ntok == 2 || ntok == 3)) {
    cmd_cfg(tok, ntok, resp, n);
  } else if (is("HELLO") || is("HB") || is("STATUS") || is("DIAG") || is("ARM") ||
             is("DISARM") || is("SET") || is("SENSE") || is("TRIG") || is("RESET") || is("CFG")) {
    valid = false;
    reply2(resp, n, "ERR", cmd);  // known command, bad arguments
    std::size_t l = std::strlen(resp);
    std::snprintf(resp + l, n - l, " ARGS");
  } else {
    valid = false;
    reply(resp, n, "ERR UNKNOWN");
  }

  if (valid) last_cmd_ = now_;
  track_feedback();
  update_outputs();
  return has_reply;
}

void Core::cmd_arm(char* resp, std::size_t n) {
  const char* why = nullptr;
  if (fault_ != Fault::NONE) why = "FAULT";
  else if (!in_.estop_ok) why = "ESTOP";
  else if (!in_.door_closed) why = "DOOR";
  else if (!in_.trip_ok) why = "TRIP";
  if (why) {
    reply2(resp, n, "ERR ARM", why);
    return;
  }
  armed_ = true;  // key may be DRY: ARMED+DRY allows sensing, never the arc
  reply(resp, n, "OK ARM");
}

void Core::cmd_trig(bool on, char* resp, std::size_t n) {
  if (!on) {  // switching OFF is always accepted, in every state
    set_trigger(false);
    reply(resp, n, "OK TRIG 0");
    return;
  }
  if (trig_) {  // already on (conditions are re-checked every step)
    reply(resp, n, "OK TRIG 1");
    return;
  }
  const char* why = nullptr;
  if (fault_ != Fault::NONE) why = "FAULT";
  else if (sense_) {
    why = "INTERLOCK";  // host bug: asked for arc while sense is on
    latch(Fault::INTERLOCK);
  } else if (!in_.estop_ok) why = "ESTOP";
  else if (!in_.door_closed) why = "DOOR";  // (ARMED + door open is a DOOR fault)
  else if (!armed_) why = "NOT_ARMED";
  else if (!in_.key_live) why = "KEY_DRY";
  else if (since(welder_since_) < static_cast<uint32_t>(cfg_.welder_ready_ms)) why = "WELDER_START";
  else if (!in_.motion_ok) why = "MOTION";
  else if (cfg_.gas_required && !in_.gas_ok) why = "GAS";
  else if (cfg_.fume_required && !in_.fume_ok) why = "FUME";
  else if (!in_.current_valid) why = "I_SENSOR";  // could not detect the arc
  else if (since(sense_off_since_) < static_cast<uint32_t>(cfg_.sense_gap_ms)) why = "SENSE_GAP";
  else if (cfg_.relay_fb && !in_.k2_released) why = "RELAY_FB";
  if (why) {
    reply2(resp, n, "ERR TRIG", why);
    return;
  }
  set_trigger(true);
  reply(resp, n, "OK TRIG 1");
}

void Core::cmd_sense(bool on, char* resp, std::size_t n) {
  if (!on) {
    set_sense(false);
    reply(resp, n, "OK SENSE 0");
    return;
  }
  if (sense_) {
    reply(resp, n, "OK SENSE 1");
    return;
  }
  const char* why = nullptr;
  if (fault_ != Fault::NONE) why = "FAULT";
  else if (trig_) {
    why = "INTERLOCK";  // host bug: asked for sense while the trigger is on
    latch(Fault::INTERLOCK);
  } else if (!in_.estop_ok) why = "ESTOP";
  else if (since(trig_off_since_) < static_cast<uint32_t>(cfg_.sense_gap_ms)) why = "TRIG_GAP";
  else if (!in_.current_valid) why = "I_SENSOR";  // cannot prove output is dead
  else if (iabs(in_.current_da) >= kSenseMaxCurrentDa) why = "CURRENT";
  else if (cfg_.relay_fb && !in_.k1_released) why = "RELAY_FB";
  if (why) {
    reply2(resp, n, "ERR SENSE", why);
    return;
  }
  set_sense(true);
  reply(resp, n, "OK SENSE 1");
}

void Core::cmd_reset(char* resp, std::size_t n) {
  if (fault_ == Fault::NONE) {
    reply(resp, n, "OK RESET");
  } else if (trig_) {
    reply(resp, n, "ERR RESET TRIG_ON");  // unreachable by design; kept explicit
  } else if (!in_.estop_ok) {
    reply(resp, n, "ERR RESET ESTOP");
  } else {
    fault_ = Fault::NONE;  // state becomes IDLE: the host must ARM again
    reply(resp, n, "OK RESET");
  }
}

void Core::cmd_set(char** tok, int ntok, char* resp, std::size_t n) {
  int32_t feed = 0, volt = 0;
  if (ntok != 3 || !parse_int(tok[1], &feed) || !parse_int(tok[2], &volt)) {
    reply(resp, n, "ERR SET ARGS");
  } else if (feed < 0 || feed > kSetMaxMv || volt < 0 || volt > kSetMaxMv) {
    reply(resp, n, "ERR SET RANGE");
  } else if (!armed_) {
    reply(resp, n, "ERR SET NOT_ARMED");
  } else {
    feed_mv_ = feed;
    volt_mv_ = volt;
    std::snprintf(resp, n, "OK SET %ld %ld", static_cast<long>(feed), static_cast<long>(volt));
  }
}

void Core::cmd_cfg(char** tok, int ntok, char* resp, std::size_t n) {
  const CfgRow* row = nullptr;
  for (const CfgRow& r : kCfgTable)
    if (std::strcmp(tok[1], r.name) == 0) row = &r;
  if (!row) {
    reply(resp, n, "ERR CFG BAD_KEY");
    return;
  }
  if (ntok == 2) {  // read-back
    std::snprintf(resp, n, "OK CFG %s %ld", row->name, static_cast<long>(cfg_.*(row->field)));
    return;
  }
  int32_t v = 0;
  if (!parse_int(tok[2], &v)) {
    reply(resp, n, "ERR CFG ARGS");
    return;
  }
  if (v < row->lo || v > row->hi) {
    reply(resp, n, "ERR CFG RANGE");
    return;
  }
  if (active()) {  // never retune supervision limits mid-process
    reply(resp, n, "ERR CFG BUSY");
    return;
  }
  cfg_.*(row->field) = v;
  std::snprintf(resp, n, "OK CFG %s %ld", row->name, static_cast<long>(v));
}

void Core::cmd_diag(char* resp, std::size_t n) const {
  std::snprintf(resp, n,
                "OK DIAG raw_touch=%d k1fb=%d k2fb=%d fume=%d iok=%d armed=%d "
                "hb_age=%lu evdrop=%lu",
                in_.touch_raw ? 1 : 0, in_.k1_released ? 0 : 1, in_.k2_released ? 0 : 1,
                in_.fume_ok ? 1 : 0, in_.current_valid ? 1 : 0, armed_ ? 1 : 0,
                static_cast<unsigned long>(since(last_cmd_)),
                static_cast<unsigned long>(ev_dropped_));
}

void Core::format_status(char* out, std::size_t len) const {
  std::snprintf(out, len,
                "OK STATUS state=%s estop=%d key=%s door=%d gas=%d touch=%d arc=%d "
                "i=%ld v=%ld trig=%d sense=%d fault=%s fume=%d trip=%d motion=%d "
                "welder=%d fan=%d unlock=%d feed=%ld volt=%ld t=%lu",
                state_name(state()), in_.estop_ok ? 1 : 0, in_.key_live ? "LIVE" : "DRY",
                in_.door_closed ? 1 : 0, in_.gas_ok ? 1 : 0, touch_reported() ? 1 : 0,
                arc_ok_ ? 1 : 0, static_cast<long>(in_.current_da),
                static_cast<long>(in_.voltage_dv), out_.trigger ? 1 : 0, out_.sense ? 1 : 0,
                fault_name(fault_), in_.fume_ok ? 1 : 0, in_.trip_ok ? 1 : 0,
                in_.motion_ok ? 1 : 0, out_.welder ? 1 : 0, out_.fan ? 1 : 0,
                out_.unlock ? 1 : 0, static_cast<long>(out_.feed_mv),
                static_cast<long>(out_.volt_mv), static_cast<unsigned long>(now_));
}

// ------------------------------------------------------ 5. output gate -----
void Core::update_outputs() {
  // Independent re-statement of the rules. If the state machine above ever
  // asked for something unsafe, this gate still refuses (and the fuzz test
  // checks that it never has to).
  const bool healthy = fault_ == Fault::NONE && in_.estop_ok;
  out_.trigger = trig_ && !sense_ && armed_ && healthy && in_.key_live && in_.door_closed &&
                 in_.trip_ok && in_.motion_ok && (!cfg_.gas_required || in_.gas_ok) &&
                 (!cfg_.fume_required || in_.fume_ok);
  out_.sense = sense_ && !trig_ && healthy;

  out_.lamp_red = fault_ != Fault::NONE || !in_.estop_ok;
  out_.lamp_amber = !in_.key_live;
  out_.lamp_blue = out_.trigger;
  out_.lamp_green = fault_ == Fault::NONE && in_.estop_ok && in_.door_closed;

  // Second way to stop the arc: if the trigger relay or the welder does not obey,
  // take the welder's mains away. Stays off until RESET.
  out_.welder = in_.estop_ok && fault_ != Fault::ARC_STUCK && fault_ != Fault::INTERLOCK;
  const bool powered = out_.welder && in_.key_live;
  if (powered && !welder_powered_) welder_since_ = now_;
  welder_powered_ = powered;

  if (!armed_ || !healthy) feed_mv_ = volt_mv_ = 0;
  out_.feed_mv = feed_mv_;
  out_.volt_mv = volt_mv_;

  const uint32_t quiet = since(last_arc_);
  out_.fan = trig_ || (armed_ && in_.key_live) ||
             (had_arc_ && quiet < static_cast<uint32_t>(cfg_.fan_run_ms));
  out_.unlock = !armed_ && !trig_ && !sense_ && !arc_ok_ &&
                (!had_arc_ || quiet >= static_cast<uint32_t>(cfg_.unlock_ms));
}

}  // namespace wis

<!-- SPDX-License-Identifier: Apache-2.0 -->
# Weld I/O Supervisor (WIS): firmware and host protocol

The WIS is a Raspberry Pi Pico (RP2040) between the PC, the safety chain and the
MIG welder. It drives the **weld-trigger relay K1**, the **touch-sense relay
K2**, the coil of the **welder's mains contactor KM3**, the fume fan and the door
lock. It reads the touch circuit, arc current and voltage, key, door, gas, airflow,
torch coupling, motion controller and relay contacts. It enforces interlocks and a
heartbeat watchdog on its own, without help from the PC. The board and wiring are
in the [electrical guide](../../docs/electrical.md).

```
 PC (openweld.io.supervisor) ──USB CDC──► Pico WIS ──► K1 (welder trigger)   ┐ hardware interlocks
                                            │     ├──► K2 (touch sense)     ┘ (24V_SAFE, key, NC aux)
                                            │     └──► KM3 (welder mains), fan, door lock, 0–10 V settings
  safety relay, key, door, gas, air, trip ─►│◄── touch opto, current, voltage, K1/K2 feedback, motion OK
```

> **The firmware is the second layer.** Hardware alone makes the arc
> impossible without 24V_SAFE (safety relay), the key in LIVE, and K2 released.
> K2's force-guided NC contact sits in K1's coil chain. The firmware adds
> process supervision (heartbeat, no-arc, arc-lost, door, gas, relay feedback)
> and diagnostics. Do not remove a hardware interlock because "the firmware
> checks it too".

## 1. Files

| File | Role |
|---|---|
| `src/wis_core.h/.cpp` | All logic. Pure C++17: no Arduino, no heap, no clock of its own. |
| `src/wis_analog.h` | Integer ADC scaling: ratiometric Hall current, arc voltage. |
| `weld_supervisor.ino` | Arduino-pico glue: pins, ADC, USB serial, hardware watchdog. |
| `test/test_wis_core.cpp` | 65 host tests, including a 10 000-sequence fuzz test. |
| `test/ino_smoke.cpp` + `test/stub/` | Compiles the real `.ino` against a tiny Arduino stub and runs `setup()`/`loop()`. |
| `build.sh` | Compiles for the real chip with arduino-cli. |
| `test/wis_host_sim.cpp` | Runs the real core over stdin/stdout, so the Python client can be tested end to end. |

## 2. Build, test, flash

```bash
make -C firmware/weld_supervisor test        # unit + fuzz + sketch smoke test
make -C firmware/weld_supervisor sanitize    # same tests under ASan/UBSan
WIS_FUZZ_SEED=7 make -C firmware/weld_supervisor test   # another fuzz seed
firmware/weld_supervisor/build.sh            # for the Pico, needs arduino-cli
```

Flashing (needs the Arduino toolchain):

1. Arduino IDE 2.x → *Boards Manager* → install **"Raspberry Pi Pico/RP2040"**
   by Earle F. Philhower III. (Or use arduino-cli with the same core.)
2. Open `weld_supervisor.ino`, board **Raspberry Pi Pico**, USB stack
   **Pico SDK**, then upload. The IDE compiles `src/` automatically.
3. Open a serial terminal on the new port and type `HELLO`. You should see
   `OK HELLO openweld-wis 0.2.0 proto=2`.

**Bench test of a bare Pico** (no relays wired): the K1/K2 feedback inputs float
HIGH, which reads as "relay energised while commanded off". About 50 ms after
boot you therefore get `EV FAULT INTERLOCK`. This is correct fail-safe
behaviour. For a bench session either jumper GP7 and GP8 to GND (this simulates
"relays released"), or send `CFG relay_fb 0` and then `RESET`. The Hall input
must also be plausible: with no transducer fitted, `SENSE 1` and `TRIG 1` answer
`ERR ... I_SENSOR`. Two equal resistors from 5 V to 0 V, with their middle on the
sensor input, stand in for a sensor at 0 A.

## 3. Transport and framing

* USB CDC serial. The 115200 baud setting is nominal (USB ignores it).
* ASCII lines ending in `\n`. A `\r` is ignored, so CR LF also works.
* Host→WIS lines may be **at most 80 characters**. A longer line is
  discarded up to its `\n` and answered once with `ERR TOOLONG`.
* Blank lines are ignored. Bytes outside printable ASCII cause the line to be
  answered with `ERR UNKNOWN`. TAB counts as a space.
* The command word is case-insensitive (`status` works). Arguments are not.
* Every command except `HB` gets exactly one reply, in order. Replies start with
  `OK <CMD>` or `ERR <CMD> <REASON>`. The exceptions are `ERR UNKNOWN` and
  `ERR TOOLONG`, which carry no command word.
* Asynchronous events start with `EV ` and can appear between replies. Any
  line that starts with `EV ` is an event, never a reply.
* The WIS never blocks on USB. If the host stops reading, output lines are
  dropped instead (counted in the sketch) and the control loop keeps running.

## 4. States

```
                 ARM (estop ok, door closed, coupling ok)
        ┌──────┐ ───────────────────────────────────► ┌───────┐
        │ IDLE │ ◄─────────────────────────────────── │ ARMED │◄──────────┐
        └──┬───┘  DISARM / key turned (either way)    └──┬──┬─┘           │
   SENSE 1 │  ▲ SENSE 0                         SENSE 1  │  │ TRIG 1       │ TRIG 0
           ▼  │                                          ▼  ▼ (key LIVE,   │
        ┌──────┐  (from IDLE or ARMED)          ┌───────┐ ┌─────┐ gap ok)  │
        │SENSE │ ...........................    │ SENSE │ │ ARC │──────────┘
        └──────┘                                └───────┘ └─────┘
   any state ──(fault)──► FAULT ──RESET (estop ok)──► IDLE   (must ARM again)
```

`STATUS state=` follows this priority: `FAULT` > `ARC` (trigger on) > `SENSE`
(sense on) > `ARMED` > `IDLE`. "Active" means ARMED, SENSE or ARC. While
active, the heartbeat watchdog runs.

## 5. Commands

| Command | Reply | Notes |
|---|---|---|
| `HELLO` | `OK HELLO openweld-wis <fw> proto=2` | Check `proto=2` on connect. |
| `HB [<seq>]` | *(none)* | Heartbeat. `<seq>` is optional, digits only. A bad argument gives `ERR HB ARGS`. |
| `STATUS` | `OK STATUS state=… estop=… key=… door=… gas=… touch=… arc=… i=… v=… trig=… sense=… fault=… fume=… trip=… motion=… welder=… fan=… unlock=… feed=… volt=… t=…` | See §7. |
| `DIAG` | `OK DIAG raw_touch=… k1fb=… k2fb=… fume=… iok=… armed=… hb_age=… evdrop=…` | Commissioning aid. |
| `ARM` | `OK ARM` / `ERR ARM FAULT\|ESTOP\|DOOR\|TRIP` | Allowed in DRY. ARMED + DRY permits sensing but never the arc. |
| `DISARM` | `OK DISARM` | Trigger off, sense off, not armed. Always accepted. It does **not** clear a fault. |
| `SENSE 1` | `OK SENSE 1` / `ERR SENSE <reason>` | Reasons, first match wins: `FAULT`, `INTERLOCK`*, `ESTOP`, `TRIG_GAP`, `I_SENSOR`, `CURRENT`, `RELAY_FB`. Allowed from IDLE or ARMED. |
| `SENSE 0` | `OK SENSE 0` | Always accepted. |
| `TRIG 1` | `OK TRIG 1` / `ERR TRIG <reason>` | Reasons, first match wins: `FAULT`, `INTERLOCK`*, `ESTOP`, `DOOR`, `NOT_ARMED`, `KEY_DRY`, `WELDER_START`, `MOTION`, `GAS`, `FUME`, `I_SENSOR`, `SENSE_GAP`, `RELAY_FB`. |
| `TRIG 0` | `OK TRIG 0` | **Always accepted, in every state.** |
| `SET <feed> <volt>` | `OK SET <feed> <volt>` / `ERR SET NOT_ARMED\|RANGE\|ARGS` | Control voltages for wire feed and welding voltage, 0 to 10000 mV. Back to 0 on `DISARM` and on any fault. |
| `RESET` | `OK RESET` / `ERR RESET ESTOP` | Clears a latched fault if the trigger is off and the safety chain is closed. The state becomes IDLE. If the cause is still present (for example a welded relay), the fault latches again. |
| `CFG <key>` | `OK CFG <key> <value>` | Read back a setting. |
| `CFG <key> <int>` | `OK CFG <key> <value>` / `ERR CFG BAD_KEY\|ARGS\|RANGE\|BUSY` | Only when not active (`BUSY` otherwise). Settings are not stored across power cycles. |
| anything else | `ERR UNKNOWN` | Known command, wrong arguments: `ERR <CMD> ARGS`. |

\* `INTERLOCK` is a request that would turn trigger and sense on together. That
is a host bug, so the request also **latches the INTERLOCK fault**.

Refusal reasons in detail:

| Reason | Meaning |
|---|---|
| `NOT_ARMED` | Send `ARM` first. Also appears after the key was turned, which disarms. |
| `KEY_DRY` | Key switch in DRY. The arc is impossible in hardware as well. |
| `SENSE_GAP` / `TRIG_GAP` | Break-before-make: the other relay was released less than `sense_gap_ms` ago. |
| `WELDER_START` | The welder got its mains less than `welder_ready_ms` ago. |
| `MOTION` | The motion controller is off or not healthy. |
| `FUME` | `fume_required=1` and the airflow switch is open. `ARM` starts the fan. |
| `CURRENT` | \|I\| ≥ 5.0 A. The welder output may be live, so the sense circuit must not be connected. |
| `I_SENSOR` | The Hall transducer reading is implausible (supply out of 4.0–5.37 V, or output stuck at a rail). |
| `RELAY_FB` | The other relay's force-guided feedback contact says it is not released (yet). |
| `GAS` | `gas_required=1` and the gas pressure switch is open. |

## 6. Faults

Any fault, in the same millisecond it is detected:

* drops trigger and sense,
* clears ARMED,
* emits `EV FAULT <CODE>`,
* latches until `RESET`.

Only the **first** fault code is kept. The checks run in this order of
precedence:

| Code | Condition | Boundary (defaults) |
|---|---|---|
| `ESTOP` | Safety chain (24V_SAFE) open while active. In IDLE this is only reported (`EV ESTOP 0`, red lamp). | immediate |
| `DOOR` | Door open while ARMED or ARC. Touch-sensing from IDLE does not need the door: it uses 12 V and no arc. | immediate |
| `TRIP` | Torch coupling opened (collision) while ARMED or ARC. | immediate |
| `KEY` | Key not LIVE while the trigger is on. | immediate |
| `GAS` | `gas_required=1` and gas lost while the trigger is on. | immediate |
| `MOTION` | Motion controller not healthy while the trigger is on. | immediate |
| `FUME` | `fume_required=1` and airflow lost while the trigger is on. | immediate |
| `HB_TIMEOUT` | Active, and no valid command for **more than** `hb_ms`. | 300 ms OK, 301 ms fault |
| `NO_ARC` | Trigger on, and the arc (\|I\| ≥ `arc_on_da`) never seen within `arc_start_ms`. | 2999 ms OK, 3000 ms fault |
| `ARC_LOST` | Arc was established, then below threshold for **more than** `arc_lost_ms`. | 200 ms OK, 201 ms fault |
| `STUBBED` | Current flows, but the voltage stays below `stub_dv` for **more than** `stub_ms`: the wire is stuck in the plate. | 300 ms OK, 301 ms fault |
| `ARC_STUCK` | Current above `arc_on_da` with the trigger off for **more than** `burnback_ms`. | 1000 ms OK, 1001 ms fault |
| `INTERLOCK` | Trigger and sense requested together, or a K1/K2 feedback contact disagrees with its coil for ≥ 50 ms. The 50 ms window starts at the command. | 49 ms OK, 50 ms fault |

`ARC_STUCK` and `INTERLOCK` also open the welder's mains contactor (`welder=0`) until
`RESET`: when the trigger does not work, the mains is the second way to stop the arc.

What refreshes the heartbeat: any **well-formed known command**, including
`STATUS` and refused commands such as `ERR TRIG KEY_DRY`, because they prove the
host is alive. `ERR UNKNOWN`, `ERR TOOLONG` and `ERR <CMD> ARGS` do **not**
refresh it. Every command first evaluates all timers at its own timestamp, so a
heartbeat that arrives 1 ms late cannot rescue an expired watchdog.

## 7. STATUS fields

| Field | Values | Meaning |
|---|---|---|
| `state` | `IDLE ARMED SENSE ARC FAULT` | §4 |
| `estop` | `1`/`0` | 1 = safety chain healthy (24V_SAFE present) |
| `key` | `DRY`/`LIVE` | key switch |
| `door` | `1`/`0` | 1 = closed |
| `gas` | `1`/`0` | 1 = pressure OK (raw input, reported even if not required) |
| `touch` | `1`/`0` | **0 only** while K2 is closed, settled (30 ms) and the opto LED is lit (circuit proven, not touching). Sense off, settling, an open wire or a real contact all read 1. |
| `arc` | `1`/`0` | \|I\| ≥ `arc_on_da` |
| `i` | int | Arc current in 0.1 A, signed (the sign shows the clamp orientation). |
| `v` | int | Arc voltage in 0.1 V (optional channel, 0 if not fitted). |
| `trig`, `sense` | `1`/`0` | Actual K1/K2 coil outputs. |
| `fault` | code or `NONE` | Latched fault. |
| `fume`, `trip`, `motion` | `1`/`0` | Airflow, torch coupling seated, motion controller healthy. |
| `welder`, `fan`, `unlock` | `1`/`0` | Outputs: welder mains allowed, fume fan, door may be unlocked. |
| `feed`, `volt` | int | Control voltages now at the outputs, mV. |
| `t` | uint32 | Supervisor time in ms. It wraps after 49.7 days, and all timers are wrap-safe. |

## 8. Events (WIS → host)

| Event | When |
|---|---|
| `EV TOUCH 0` / `EV TOUCH 1` | Debounced (2 ms) touch changes, **only while sense is on and settled**. After `SENSE 1` the baseline is "dark", so a healthy circuit first produces `EV TOUCH 0` about 30 ms later. Then `EV TOUCH 1` means contact. |
| `EV ARC 0` / `EV ARC 1` | Arc-current threshold crossed (any state). |
| `EV FAULT <CODE>` | A fault latched. |
| `EV ESTOP 0` / `EV ESTOP 1` | The safety chain opened or closed. |
| `EV KEY DRY` / `EV KEY LIVE` | Key switch turned. This also **disarms**. |
| `EV DOOR 0` / `EV DOOR 1` | Door opened or closed. |
| `EV BOOT POR` / `EV BOOT WDT` | Sent once to the first host that connects after boot. `WDT` means the hardware watchdog reset the Pico. |

The event queue holds 16 lines. If it overflows, the oldest is dropped and
`DIAG evdrop` counts it. Events are a convenience: decisions must use `STATUS`.

## 9. Configuration (`CFG`)

| Key | Default | Range | Unit / meaning |
|---|---|---|---|
| `arc_on_da` | 100 | 10–2000 | Arc-present threshold, 0.1 A (default 10.0 A). |
| `arc_start_ms` | 3000 | 100–10000 | Maximum time from trigger to arc. |
| `arc_lost_ms` | 200 | 10–2000 | Maximum time below the threshold once the arc is established. |
| `hb_ms` | 300 | 50–2000 | Heartbeat timeout. The host sends `HB` every ≤ 100 ms. |
| `sense_gap_ms` | 50 | 20–1000 | Break-before-make gap. The minimum of 20 ms covers relay release time. |
| `gas_required` | 0 | 0/1 | 1: `TRIG` needs the gas pressure switch closed, and losing gas while the trigger is on is a fault. |
| `relay_fb` | 1 | 0/1 | 1: check the K1/K2 force-guided feedback contacts. Leave this at 1 on a real cell. |

| `fume_required` | 0 | 0/1 | 1: `TRIG` needs airflow, and losing it is a fault. |
| `welder_ready_ms` | 5000 | 0–60000 | Start-up time of the welder after its mains came on. |
| `burnback_ms` | 1000 | 100–5000 | Current must be gone this long after `TRIG 0`. |
| `stub_dv` | 0 | 0–200 | 0.1 V. Below this with current flowing means a stuck wire. 0 = off (no voltage sensor). |
| `stub_ms` | 300 | 50–2000 | How long that may last. Normal short circuits last under 20 ms. |
| `fan_run_ms` | 60000 | 0–600000 | The fan runs on after the last arc. |
| `unlock_ms` | 10000 | 0–600000 | The door stays locked after the last arc. |
| `hall_da` | 13333 | 1000–60000 | Current sensor: supply voltage divided by volts per ampere, in 0.1 A. |

Fixed constants (`wis_core.h`): sense current limit 5.0 A, relay-feedback
window 50 ms, touch debounce 2 ms, sense settle 30 ms.

## 10. Host obligations: a correct weld cycle

```
HELLO                       -> OK HELLO openweld-wis 0.2.0 proto=2
STATUS                      -> check estop=1 door=1 fault=NONE, key as expected
ARM                         -> OK ARM
SENSE 1                     -> OK SENSE 1
   wait for EV TOUCH 0 / STATUS touch=0 (timeout 500 ms => sense circuit broken, abort)
   move the torch slowly toward the work, HB every <=100 ms
   EV TOUCH 1               -> stop the motion
SENSE 0                     -> OK SENSE 0
   wait >= 50 ms (sense_gap_ms), HB
SET 2400 4600               -> OK SET 2400 4600  (only for a welder with 0-10 V inputs)
TRIG 1                      -> OK TRIG 1  (ERR TRIG KEY_DRY in a dry run: skip the arc, continue the path)
   EV ARC 1 within arc_start_ms
   travel along the joint, HB every <=100 ms
TRIG 0                      -> OK TRIG 0
   wait until the current is gone, then SENSE 1: touch=1 means the wire is stuck, do not lift
DISARM                      -> OK DISARM
```

Rules the host must follow, because the WIS cannot check them:

1. **Never start a touch search unless `touch=0` was seen after `SENSE 1`.** A
   broken sense wire reads "touch" from the start. The firmware design makes
   this fail-safe, but only if the host checks.
2. Send `HB` from the control loop itself, not from a free-running thread, so
   that a hung program really does stop the arc.
3. On any `EV FAULT`, stop the robot, then show `STATUS`/`DIAG` to the operator
   before `RESET`.
4. After the key is turned, `ARM` again. The WIS disarms on any key change.

The Python client in `openweld/io/supervisor.py` implements this protocol. Its
end-to-end tests (`tests/test_supervisor.py`) drive **this firmware
core** through the host simulator below.

## 11. Host simulator

`make sim` builds `build/wis_host_sim`.

Lines that do not start with `@` are fed byte by byte into `Core::feed()`, as
on the Pico. Time only moves when you tell it to:

| Control line | Effect |
|---|---|
| `@T +<ms>` / `@T <abs>` | Advance time, stepping the core every 1 ms. |
| `@IN k=v ...` | Set inputs: `estop door gas fume trip motion touch iok k1fb k2fb` (0/1), `key` (`DRY`/`LIVE`), `i` (dA), `v` (dV). |
| `@RELAYS auto\|manual` | In `auto`, K1/K2 feedback follows the coils (default). |
| `@OUT` | Print all outputs. |
| `@QUIT` | Exit. |

Start-up state: t = 1000 ms, healthy cell, key in **DRY**.

```bash
printf 'CFG welder_ready_ms 0\n@IN key=LIVE\nARM\nTRIG 1\n@IN i=1200\n@T +5\nSTATUS\n@T +400\nSTATUS\n' \
  | firmware/weld_supervisor/build/wis_host_sim
```

## 12. Design notes (why it is built this way)

* **Inject time and inputs.** `step(now_ms, inputs)` makes every timing rule a
  pure function that can be tested to the millisecond: 2999 ms vs 3000 ms,
  across the 32-bit wrap, after 49.7 days of uptime.
* **Unsafe defaults.** A default-constructed `Inputs` has the safety chain open,
  the key in DRY and the current sensor invalid. A forgotten field can only
  block the arc, never enable it.
* **Final output gate.** `update_outputs()` re-states every K1 condition
  independently of the state machine. The fuzz test asserts that the gate
  *never has to intervene*. In other words, the state machine alone is
  correct, and the gate is pure defence in depth.
* **Latching faults.** A fault that clears itself (for example a bouncing door
  contact) could re-enable the arc without anyone noticing. Latching forces a
  human or the host to acknowledge it.
* **Wrap-safe time.** Elapsed times use unsigned `now - then`. Old "off since"
  stamps are clamped to at most ~11.6 days in the past, so after 49.7 days they
  cannot look recent again (tested).
* **Bounded everything.** There is no heap, no recursion and no blocking USB
  writes. Each loop pass parses at most 64 bytes. The hardware watchdog
  (100 ms) resets the chip if the loop ever stalls. All outputs are then held
  off by the gate pull-downs.

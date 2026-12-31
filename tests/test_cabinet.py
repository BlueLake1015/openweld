"""Supervisor board, cabinet circuit, motion card file and firmware must describe the same machine."""

# SPDX-License-Identifier: Apache-2.0
import csv
import re

import pytest

from hardware.gantry.board import schematic
from hardware.gantry.board.kicad import parse
from hardware.gantry.cabinet import circuit, plate, safety
from hardware.gantry.cabinet.__main__ import OUT, cable_rows, wire_problems
from openweld.sim.native import ROOT

BOARD = ROOT / "hardware/gantry/board/OW-WS1"
WIRING = circuit.solve()


def test_firmware_pins_match_the_board():
    text = (ROOT / "firmware/weld_supervisor/weld_supervisor.ino").read_text()
    pins = {name: int(n) for name, n in re.findall(r"constexpr uint8_t (\w+) = (\d+);", text)}
    board = {net: schematic.GPIO[pin] for pin, net in schematic.PICO.items() if pin in schematic.GPIO}
    names = {
        "SAFE_FB": "SAFE_FB_N", "KEY_LIVE": "KEY_N", "DOOR": "DOOR_N", "GAS": "GAS_N", "FUME": "FUME_N", "K1_FB": "K1_FB_N",
        "K2_FB": "K2_FB_N", "TOUCH_N": "TOUCH_N", "K1_DRV": "K1_DRV", "K2_DRV": "K2_DRV", "LAMP_GREEN": "LAMP_G_DRV",
        "LAMP_AMBER": "LAMP_A_DRV", "LAMP_BLUE": "LAMP_B_DRV", "LAMP_RED": "LAMP_R_DRV", "FAN": "FAN_DRV", "UNLOCK": "UNLOCK_DRV",
        "TRIP": "TRIP_N", "MOTION": "MOTION_N", "PWM_FEED": "PWM_FEED", "PWM_VOLT": "PWM_VOLT", "WELDER": "WELDER_DRV",
        "ADC_I": "ADC_I", "ADC_HALL_5V": "ADC_5V", "ADC_V": "ADC_V",
    }  # fmt: skip
    assert set(names) == set(pins)
    assert {names[k]: v for k, v in pins.items()} == {k: v for k, v in board.items() if not k.startswith("DBG")}


@pytest.fixture(scope="module")
def layout():
    """Nets of every pad in the finished layout: part -> pad -> net."""
    tree = parse((BOARD / "OW-WS1.kicad_pcb").read_text())
    parts = {}
    for f in tree:
        if isinstance(f, list) and f[0] == "footprint":
            ref = next(e[2].strip('"') for e in f if isinstance(e, list) and e[:2] == ["fp_text", "reference"])
            parts[ref] = {
                p[1].strip('"'): next((e[2].strip('"/') for e in p if isinstance(e, list) and e[0] == "net"), None)
                for p in f if isinstance(p, list) and p[0] == "pad"
            }  # fmt: skip
    return parts


def test_finished_layout_matches_the_schematic_source(layout):
    for ref, (_, nets) in schematic.CONNECTORS.items():
        assert [layout[ref][str(i + 1)] for i in range(len(nets))] == nets
    assert {int(k): v for k, v in layout["U1"].items() if v and not v.startswith("unconnected")} == {k: v for k, v in schematic.PICO.items() if v}
    design = schematic.Design().build()
    assert {r for r in design.parts if r[0] != "#"} == set(layout)
    for name in ("schematic.pdf", "gerbers.zip", "parts.csv", "positions.csv"):
        assert (BOARD / name).stat().st_size > 400


def test_only_isolators_bridge_the_floating_circuits(layout):
    """Nothing but the two converters, one optocoupler and one isolator may touch both sides."""
    sides = {"touch": {"S+", "S-", "12V_T"}, "settings": {"GND_A", "15V_A", "5V_A", "PF_A", "PV_A", "FEED_OUT", "VOLT_OUT"}}
    logic = {"GND", "+24V", "+3V3", "24V_SAFE", "+5V"}
    bridges = {s: {r for r, pads in layout.items() if set(pads.values()) & nets and set(pads.values()) & logic} for s, nets in sides.items()}
    assert bridges == {"touch": {"U12", "U13"}, "settings": {"U14", "U16"}}
    assert layout["U13"]["3"] == "GND" and layout["U13"]["4"] == "TOUCH_N" and layout["U13"]["2"] == "S-"  # optocoupler
    assert not any(set(p.values()) & sides["touch"] and set(p.values()) & sides["settings"] for p in layout.values())


def test_input_and_output_values():
    """24 V inputs: surely off at 5 V and on at 15 V and above. Relay drivers stay within the transistor's 55 V."""
    r1, r2, v_led = 4700.0, 470.0, 1.2
    led = lambda v: max(0.0, (v - v_led) / r1 - v_led / r2) if v > v_led else 0.0  # noqa: E731
    need = 3.3 * 0.9 / 10e3  # pulls the pin low through 10 k
    assert led(5.0) == 0.0 and led(12.0) == 0.0
    assert led(19.2) * 1.5 > 3 * need  # weak supply, worst optocoupler at low current
    assert ((28.8 - v_led) ** 2) / r1 < 0.25  # W in a 1206 resistor
    assert 40.6 + 1.0 < 55 * 0.8  # SMAJ33A breakdown at a few hundred mA against the AO3422 rating


def test_cabinet_circuit_is_complete():
    assert circuit.problems(WIRING) == [] and plate.layout_problems() == [] and wire_problems(WIRING) == []
    n = plate.numbers()
    assert n["load_24v_a"] < 0.7 * n["supply_24v_a"] and n["load_36v_a"] < 0.7 * n["supply_36v_a"] and n["rise_k"] < 20


def test_motion_card_file_uses_the_same_terminals():
    hal = (ROOT / "motion/gantry/mesa.hal").read_text()
    got = {}
    for net, pin in re.findall(r"^net ([\w-]+) hm2_7i95\.0\.inmux\.00\.input-(\d\d)", hal, re.M):
        got[net] = int(pin)
    want = {{"safe": "safe-supply"}.get(k, k): v for k, v in circuit.INPUTS.items()}
    assert got == want
    outs = dict(re.findall(r"^net ([\w-]+) .*ssr\.00\.out-(\d\d)", hal, re.M))
    assert {k: int(v) for k, v in outs.items()} == {"brake-open": 0, "motion-ok": 1, "door-idle": 2}
    assert circuit.OUTPUTS == {"brake": 0, "motion-ok": 1, "door-idle": 2}
    # Terminal tables of the Mesa 7I95T manual, version 1.0
    assert [circuit.card_in(k).pin for k in ("home-0", "home-1", "home-2", "home-3", "safe", "relay-off")] == ["TB6.1", "TB6.2", "TB6.4", "TB6.5", "TB6.7", "TB6.11"]
    assert (circuit.card_out("brake").a, circuit.card_out("door-idle").b) == ("TB5.14", "TB5.17")
    step = {f"{a.pin}": b.pin for s in circuit.SHEETS if s.title.startswith("Step") for a, b in s.columns}
    assert (step["TB3.2"], step["TB3.3"], step["TB3.22"], step["TB3.23"]) == ("PUL-", "PUL+", "DIR-", "DIR+")


def test_normal_operation():
    m = safety.Machine()
    assert not m.motor_power and not m.k0
    assert m.reset() and m.motor_power and not m.brake_open and not m.welder_mains  # key in DRY: welder has no mains
    m.set(brake=True, trigger=True, motion_ok=True)
    assert m.brake_open and not m.trigger
    m.key_live = True
    m.settle()
    assert m.arc_possible
    m.set(sense=True)
    assert "K2" not in m.pulled  # both relays asked for: the first one wins
    m.set(trigger=False).set(sense=True)
    assert "K2" in m.pulled and not m.trigger
    m.set(sense=False, unlock=True, brake=False).set(door_idle=True)
    assert m.locked and m.press("S6") and not m.locked and not m.k0  # unlocking alone stops the machine
    m.release("S6")
    assert not m.motor_power and m.reset()


@pytest.mark.parametrize("stop", safety.DEMANDS)
def test_stops_and_no_automatic_restart(stop):
    m = safety.welding()
    assert m.motor_power and m.brake_open and m.arc_possible
    safety.DEMANDS[stop](m)
    assert not (m.motor_power or m.brake_open or m.trigger or m.welder_mains)
    m.release("S1", "S2").door(True)
    assert not (m.motor_power or m.brake_open or m.trigger or m.welder_mains)
    assert m.reset() and m.motor_power


def test_no_single_fault_defeats_a_stop():
    rows = safety.study()
    assert len(rows) > 130
    assert not [r for r in rows if "FAILS" in str(r)]
    assert not [r for r in rows if r.get("dry") == "ARC POSSIBLE"]
    hidden = [r["fault"] for r in rows if r.get("one_left") and r["noticed"] == "no"]
    assert hidden == ["wire BRAKE- touches 0 V"]  # known: the brake test before each shift does not find it either


def test_two_faults_can_defeat_it():
    """The study must be able to fail, otherwise it proves nothing."""
    m = safety.welding(safety.Faults(stuck={"KM1", "KM2"}))
    m.press("S1")
    assert m.motor_power
    m = safety.welding(safety.Faults(stuck={"K1", "KM3"}))
    m.press("S1")
    assert m.arc_possible


def test_lists_are_current():
    with (OUT / "wires.csv").open() as f:
        assert len(list(csv.DictReader(f))) == len(WIRING.wires)
    with (OUT / "terminals.csv").open() as f:
        assert len(list(csv.DictReader(f))) == len(WIRING.terminals)
    with (OUT / "faults.csv").open() as f:
        assert len(list(csv.DictReader(f))) == len(safety.single_faults())
    ids = {r["id"] for r in cable_rows(WIRING)}
    assert {"W11", "W25", "W42", "W48", "W61", "W63", "W80"} <= ids and (OUT / "circuit.pdf").stat().st_size > 50000

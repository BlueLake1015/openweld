"""Schematic of OW-WS1, the weld supervisor board. This file is the single source for the
netlist, the parts list and the layout. Pin names must match the firmware."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from collections import Counter
from pathlib import Path

from .kicad import Sheet, parse

NAME = "OW-WS1"
R06, C06 = "Resistor_SMD:R_0805_2012Metric", "Capacitor_SMD:C_0805_2012Metric"
R12, SOD, SMA = "Resistor_SMD:R_1206_3216Metric", "Diode_SMD:D_SOD-123", "Diode_SMD:D_SMA"
SOT = "Package_TO_SOT_SMD:SOT-23"
FUSE = "Fuse:Fuseholder_Cylinder-5x20mm_Schurter_0031_8201_Horizontal_Open"

# Pico pin -> net. GP numbers in the comment are what the firmware uses.
PICO = {
    1: "DBG_TX", 2: "DBG_RX", 3: "GND", 4: "SAFE_FB_N", 5: "KEY_N", 6: "DOOR_N", 7: "GAS_N", 8: "GND", 9: "FUME_N",
    10: "K1_FB_N", 11: "K2_FB_N", 12: "TOUCH_N", 13: "GND", 14: "K1_DRV", 15: "K2_DRV", 16: "LAMP_G_DRV",
    17: "LAMP_A_DRV", 18: "GND", 19: "LAMP_B_DRV", 20: "LAMP_R_DRV", 21: "FAN_DRV", 22: "UNLOCK_DRV", 23: "GND",
    24: "TRIP_N", 25: "MOTION_N", 26: "PWM_FEED", 27: "PWM_VOLT", 28: "GND", 29: "WELDER_DRV", 30: "RUN", 31: "ADC_I",
    32: "ADC_5V", 33: "GND", 34: "ADC_V", 35: None, 36: "+3V3", 37: None, 38: "GND", 39: "VSYS", 40: None,
}  # fmt: skip
GPIO = {
    1: 0, 2: 1, 4: 2, 5: 3, 6: 4, 7: 5, 9: 6, 10: 7, 11: 8, 12: 9, 14: 10, 15: 11, 16: 12, 17: 13, 19: 14, 20: 15,
    21: 16, 22: 17, 24: 18, 25: 19, 26: 20, 27: 21, 29: 22, 31: 26, 32: 27, 34: 28,
}  # fmt: skip

# Connectors. The cabinet drawings use the same table.
CONNECTORS = {
    "X1": ("Supply", ["+24V_IN", "GND", "PE", "24V_SAFE"]),
    "X2": ("Inputs", ["24V_OUT", "KEY", "DOOR", "GAS", "FUME", "24V_OUT", "K1_FB", "K2_FB", "TRIP", "MOTION", "24V_OUT", "GND"]),
    "X3": ("Relays", ["K1_CHAIN", "K1_A2", "K2_CHAIN", "K2_A2", "WELDER_A2", "GND"]),
    "X4": ("Stack light", ["LAMP_COM", "LAMP_G", "LAMP_A", "LAMP_B", "LAMP_R", "GND"]),
    "X5": ("Fan, door", ["24V_OUT", "FAN_A2", "UNLOCK_A2", "GND"]),
    "X6": ("Touch circuit", ["S+", "S-"]),
    "X7": ("Current sensor", ["5V_HALL", "GND", "I_ARC", "GND"]),
    "X8": ("Voltage sensor", ["24V_OUT", "GND", "V_ARC", "GND"]),
    "X9": ("Welder settings", ["FEED_OUT", "GND_A", "VOLT_OUT", "GND_A"]),
}  # fmt: skip
INPUTS = [
    ("24V_SAFE", "SAFE_FB_N"), ("KEY", "KEY_N"), ("DOOR", "DOOR_N"), ("GAS", "GAS_N"), ("FUME", "FUME_N"),
    ("K1_FB", "K1_FB_N"), ("K2_FB", "K2_FB_N"), ("TRIP", "TRIP_N"), ("MOTION", "MOTION_N"),
]  # fmt: skip
OUTPUTS = [
    ("K1_DRV", "K1_A2"), ("K2_DRV", "K2_A2"), ("WELDER_DRV", "WELDER_A2"), ("FAN_DRV", "FAN_A2"), ("UNLOCK_DRV", "UNLOCK_A2"),
    ("LAMP_G_DRV", "LAMP_G"), ("LAMP_A_DRV", "LAMP_A"), ("LAMP_B_DRV", "LAMP_B"), ("LAMP_R_DRV", "LAMP_R"),
]  # fmt: skip


def pico_symbol() -> list:
    rows = []
    for n, net in PICO.items():
        left = n <= 20
        y = 24.13 - 2.54 * (n - 1) if left else -24.13 + 2.54 * (n - 21)
        name = f"GP{GPIO[n]}" if n in GPIO else {30: "RUN", 35: "ADC_VREF", 36: "3V3", 37: "3V3_EN", 39: "VSYS", 40: "VBUS"}.get(n, "GND")
        kind = {36: "power_out", 39: "power_in", 40: "power_out", 30: "input", 35: "passive", 37: "input"}.get(
            n, "bidirectional" if n in GPIO else "power_in"
        )
        rows.append(
            f'(pin {kind} line (at {-15.24 if left else 15.24} {y:.2f} {0 if left else 180}) (length 5.08) '
            f'(name "{name}" (effects (font (size 1.1 1.1)))) (number "{n}" (effects (font (size 1.1 1.1)))))'
        )
    return parse(
        '(symbol "OW:Pico" (in_bom yes) (on_board yes) (property "Reference" "U" (at 0 27 0) (effects (font (size 1.27 1.27)))) '
        '(property "Value" "Pico" (at 0 -27 0) (effects (font (size 1.27 1.27)))) '
        '(symbol "Pico_1_1" (rectangle (start -10.16 25.4) (end 10.16 -25.4) (stroke (width 0.25) (type default)) (fill (type background))) '
        + " ".join(rows)
        + "))"
    )


def phoenix(n: int) -> str:
    return f"Connector_Phoenix_MC:PhoenixContact_MC_1,5_{n}-G-3.5_1x{n:02d}_P3.50mm_Horizontal"


class Design(Sheet):
    def __init__(self):
        super().__init__(NAME, "OW-WS1 weld supervisor board", "A2", {"OW:Pico": pico_symbol()})
        self.n = Counter({"U": 1})  # U1 is the Pico
        self.group: dict[str, list[str]] = {}
        self.block = ""

    def add(self, prefix, lib, value, fp, x, y, rot=0, *, number=None, **kw) -> str:
        if number is None:
            self.n[prefix] += 1
            number = self.n[prefix]
        ref = f"{prefix}{number}"
        self.part(ref, lib, value, fp, x, y, rot, **kw)
        self.group.setdefault(self.block, []).append(ref)
        return ref

    def r(self, value, x, y, rot=0, fp=R06, mpn="", **kw):
        return self.add("R", "Device:R", value, fp, x, y, rot, MPN=mpn or f"{value} 1 %", **kw)

    def c(self, value, x, y, rot=0, fp=C06, mpn="", **kw):
        return self.add("C", "Device:C", value, fp, x, y, rot, MPN=mpn or f"{value} 50 V X7R", **kw)

    # ------------------------------------------------------------ cells
    def input_cell(self, i, x, y, field, gpio):
        """24 V input. The 470 ohm resistor keeps it off below about 13 V, so a leaking wire reads as open."""
        self.block = f"IN{i}"
        r1 = self.r("4k7", x, y, 90, R12, "4k7 1 % 0.25 W", text=(-3, -4.5))
        r2 = self.r("470", x + 10.16, y + 5.08, text=(1.2, -0.5))
        d = self.add("D", "Device:D", "1N4148W", SOD, x + 17.78, y + 5.08, 270, MPN="1N4148W", text=(1.2, -0.5))
        u = self.add("U", "Isolator:LTV-817S", "LTV-817S-C", "Package_DIP:SMDIP-4_W9.53mm", x + 33.02, y + 3.81, MPN="LTV-817S-C (CTR 200 to 400 %)", text=(-5, -6.5))
        r3 = self.r("10k", x + 48.26, y - 3.81, text=(1.2, -0.5))
        c = self.c("10n", x + 55.88, y + 5.08, text=(1.2, -0.5))
        self.label(field, f"{r1}.1")
        a = (x + 10.16, y)
        self.wire(f"{r1}.2", a, (x + 17.78, y), (x + 24.13, y), (x + 24.13, self.at[f"{u}.1"][1]), f"{u}.1")
        self.wire(a, f"{r2}.1", first="v")
        self.wire((x + 17.78, y), f"{d}.1", first="v")
        low = y + 11.43
        self.wire(f"{r2}.2", (x + 10.16, low), (x + 17.78, low), (x + 24.13, low), (x + 24.13, self.at[f"{u}.2"][1]), f"{u}.2")
        self.wire(f"{d}.2", (x + 17.78, low), first="v")
        self.label("GND", (x + 10.16, low), stub=2.54, side=(0, 1))
        node = (x + 48.26, self.at[f"{u}.4"][1])
        self.wire(f"{u}.4", node, (x + 55.88, node[1]), (x + 60.96, node[1]))
        self.wire(node, f"{r3}.2", first="v")
        self.wire((x + 55.88, node[1]), f"{c}.1", first="v")
        self.label(gpio, (x + 60.96, node[1]), stub=0, side=(1, 0))
        self.label("+3V3", f"{r3}.1")
        self.label("GND", f"{u}.3", f"{c}.2")

    def output_cell(self, i, x, y, drive, field):
        """Low-side switch. The TVS lets the coil voltage rise to about 40 V, so relays release fast."""
        self.block = f"OUT{i}"
        r1 = self.r("100R", x, y, 90, text=(-3, -4.5))
        r2 = self.r("100k", x + 7.62, y + 6.35, text=(1.2, -0.5))
        q = self.add("Q", "Device:Q_NMOS_GSD", "AO3422", SOT, x + 17.78, y, MPN="AO3422 (55 V, specified at 2.5 V gate)", text=(4, -1))
        d = self.add("D", "Device:D_Zener", "SMAJ33A", SMA, x + 30.48, y, 270, MPN="SMAJ33A", text=(2.2, -1))
        self.label(drive, f"{r1}.1")
        self.wire(f"{r1}.2", (x + 7.62, y), f"{q}.1")
        self.wire((x + 7.62, y), f"{r2}.1", first="v")
        top, low = y - 5.08, y + 5.08
        self.wire(f"{q}.3", (x + 20.32, top), (x + 30.48, top), (x + 38.1, top))
        self.wire((x + 30.48, top), f"{d}.1", first="v")
        self.wire(f"{q}.2", (x + 30.48, low))
        self.wire((x + 30.48, low), f"{d}.2", first="v")
        self.label(field, (x + 38.1, top), stub=0, side=(1, 0))
        self.label("GND", (x + 20.32, low), stub=2.54, side=(0, 1))
        self.label("GND", f"{r2}.2")

    def analog_cell(self, i, x, y, field, adc):
        self.block = f"AN{i}"
        r1 = self.r("10k", x, y, 90, mpn="10k 0.1 %", text=(-3, -4.5))
        r2 = self.r("15k", x + 7.62, y + 6.35, mpn="15k 0.1 %", text=(1.2, -0.5))
        c = self.c("100n", x + 17.78, y + 6.35, text=(1.2, -0.5))
        d = self.add("D", "Diode:BAT54S", "BAT54S", SOT, x + 33.02, y + 7.62, MPN="BAT54S", text=(-5, 5))
        self.label(field, f"{r1}.1")
        self.wire(f"{r1}.2", (x + 7.62, y), (x + 17.78, y), (x + 33.02, y), (x + 43.18, y))
        self.wire((x + 7.62, y), f"{r2}.1", first="v")
        self.wire((x + 17.78, y), f"{c}.1", first="v")
        self.wire((x + 33.02, y), f"{d}.3", first="v")
        self.label(adc, (x + 43.18, y), stub=0, side=(1, 0))
        self.label("GND", f"{r2}.2", f"{c}.2", f"{d}.1")
        self.label("+3V3", f"{d}.2")

    def fuse(self, number, rating, x, y, a, b):
        self.block = "FUSES"
        f = self.add("F", "Device:Fuse", rating, FUSE, x, y, 90, number=number, MPN=f"Fuse 5 x 20 mm, {rating} with holder Schurter 0031.8201", text=(-3, -4.5))
        self.label(a, f"{f}.1")
        self.label(b, f"{f}.2")

    # ----------------------------------------------------------- sheet
    def build(self) -> Design:
        self.text(20, 24, "24 V inputs. A broken wire reads as open.", 2.5)
        for i, (field, gpio) in enumerate(INPUTS):
            self.input_cell(i + 1, 35.56, 40.64 + 30.48 * i, field, gpio)
        self.text(135, 24, "24 V outputs, low side. Off without firmware.", 2.5)
        for i, (drive, field) in enumerate(OUTPUTS):
            self.output_cell(i + 1, 149.86, 40.64 + 30.48 * i, drive, field)

        self.block = "PICO"
        px, py = 279.4, 88.9
        u = self.add("U", "OW:Pico", "Raspberry Pi Pico", "OW:Pico", px, py, number=1, MPN="Raspberry Pi Pico SC0915 or Pico H, in two 1x20 sockets", text=(-9, -27))
        for n, net in PICO.items():
            (self.label(net, f"{u}.{n}") if net else self.nc(f"{u}.{n}"))
        self.text(240, 24, "Raspberry Pi Pico, firmware/weld_supervisor", 2.5)

        self.text(215, 134, "Connectors", 2.5)
        for i, (ref, (title, nets)) in enumerate(CONNECTORS.items()):
            self.block = ref
            n = len(nets)
            x, y = 243.84 + 50.8 * (i % 2), 154.94 + 40.64 * (i // 2)
            lib = f"Connector_Generic:Conn_01x{n:02d}"
            self.add("X", lib, title, phoenix(n), x, y, 0, number=int(ref[1:]), MPN=f"Phoenix Contact MC 1,5/ {n}-G-3,5 with plug MC 1,5/ {n}-ST-3,5", text=(2.5, -1))
            for j, net in enumerate(nets, 1):
                self.label(net, f"{ref}.{j}")
        self.block = "DEBUG"
        self.add("J", "Connector_Generic:Conn_01x04", "Debug", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", 294.64, 317.5, MPN="Pin header 1x4, 2.54 mm", text=(2.5, -1))
        for j, net in enumerate(["DBG_TX", "DBG_RX", "RUN", "GND"], 1):
            self.label(net, f"J1.{j}")

        self.power(370.84, 40.64)
        self.touch(370.84, 185.42)
        self.settings(370.84, 266.7)
        self.text(20, 327, "Arc current and voltage, 0 to 5 V scaled by 0.6", 2.5)
        for i, (field, adc) in enumerate([("I_ARC", "ADC_I"), ("5V_HALL", "ADC_5V"), ("V_ARC", "ADC_V")]):
            self.analog_cell(i + 1, 35.56 + 71.12 * i, 340.36, field, adc)
        for i in range(4):
            self.block = "HOLES"
            self.add("H", "Mechanical:MountingHole", "M3", "MountingHole:MountingHole_3.2mm_M3", 243.84 + 12.7 * i, 345.44, text=(-3, 6))
        return self

    def flag(self, net, x, y):
        self.n["#FLG"] += 1
        ref = f"#FLG{self.n['#FLG']}"
        self.part(ref, "power:PWR_FLAG", "PWR_FLAG", "", x, y)
        self.label(net, f"{ref}.1", side=(0, 1))

    def power(self, x, y):
        self.text(x - 20, 24, "Supply", 2.5)
        self.fuse(1, "2 A T", x, y, "+24V_IN", "24V_F")
        self.block = "POWER"
        d2 = self.add("D", "Device:D_Schottky", "SS34", SMA, x + 30.48, y, 180, MPN="SS34", text=(-3, -4.5))
        self.label("24V_F", f"{d2}.2")
        self.label("+24V", f"{d2}.1")
        d1 = self.add("D", "Device:D_Zener", "SMBJ28A", "Diode_SMD:D_SMB", x + 53.34, y + 5.08, 270, MPN="SMBJ28A")
        c1 = self.add("C", "Device:C_Polarized", "100u", "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm", x + 68.58, y + 5.08, MPN="100 uF 50 V, 105 C")
        c2 = self.c("100n", x + 81.28, y + 5.08)
        c3 = self.c("4u7", x + 93.98, y + 5.08, fp="Capacitor_SMD:C_1210_3225Metric", mpn="4.7 uF 50 V X7R")
        for p in (d1, c1, c2, c3):
            self.label("+24V", f"{p}.1")
            self.label("GND", f"{p}.2")
        u = self.add("U", "Regulator_Switching:R-78E5.0-0.5", "R-78E5.0-0.5", "Converter_DCDC:Converter_DCDC_RECOM_R-78E-0.5_THT", x + 116.84, y, MPN="Recom R-78E5.0-0.5", text=(-6, -8))
        self.label("+24V", f"{u}.1")
        self.label("GND", f"{u}.2")
        self.label("+5V", f"{u}.3")
        y2 = y + 35.56
        c4 = self.c("10u", x, y2, mpn="10 uF 16 V X7R")
        self.label("+5V", f"{c4}.1")
        self.label("GND", f"{c4}.2")
        d3 = self.add("D", "Device:D_Schottky", "B5819W", SOD, x + 22.86, y2 - 3.81, 180, MPN="B5819W", text=(-3, -4.5))
        self.label("+5V", f"{d3}.2")
        self.label("VSYS", f"{d3}.1")
        fb = self.add("L", "Device:L", "600R", "Inductor_SMD:L_0805_2012Metric", x + 45.72, y2 - 3.81, 90, MPN="Ferrite bead 600 ohm at 100 MHz, 0805", text=(-3, -4.5))
        self.label("+5V", f"{fb}.1")
        self.label("5V_HALL", f"{fb}.2")
        c5 = self.c("10u", x + 63.5, y2, mpn="10 uF 16 V X7R")
        self.label("5V_HALL", f"{c5}.1")
        self.label("GND", f"{c5}.2")
        c6 = self.c("10n", x + 81.28, y2, fp="Capacitor_SMD:C_1206_3216Metric", mpn="10 nF 1 kV X7R")
        self.label("PE", f"{c6}.1")
        self.label("GND", f"{c6}.2")
        r = self.r("1M", x + 93.98, y2, fp=R12)
        self.label("PE", f"{r}.1")
        self.label("GND", f"{r}.2")
        y3 = y2 + 27.94
        for i, (net, name) in enumerate([("+24V", "24 V"), ("24V_SAFE", "SAFE")]):
            r = self.r("4k7", x + 25.4 * i, y3, fp=R12, mpn="4k7 1 % 0.25 W")
            led = self.add("D", "Device:LED", name, "LED_SMD:LED_0805_2012Metric", x + 25.4 * i, y3 + 10.16, 90, MPN="Green LED 0805", text=(3, -0.5))
            self.label(net, f"{r}.1")
            self.wire(f"{r}.2", f"{led}.2", first="v")
            self.label("GND", f"{led}.1")
        for i, net in enumerate(["+24V", "GND", "24V_SAFE", "+24V_IN", "5V_HALL", "PE", "VSYS", "24V_F"]):
            self.flag(net, x + 63.5 + 12.7 * i, y3)
        y4 = y3 + 30.48
        self.fuse(3, "0.5 A F", x, y4, "24V_SAFE", "K1_CHAIN")
        self.fuse(4, "0.5 A F", x + 38.1, y4, "+24V", "K2_CHAIN")
        self.fuse(6, "0.5 A F", x + 76.2, y4, "+24V", "24V_OUT")
        self.fuse(7, "1 A F", x + 114.3, y4, "+24V", "LAMP_COM")
        self.block = "POWER"

    def touch(self, x, y):
        self.text(x - 20, y - 14, "Touch circuit. Floats with the welding circuit. Dark = contact, broken lead or relay K2 open.", 2.5)
        self.block = "TOUCH"
        u = self.add("U", "Converter_DCDC:TMA-2412S", "TMA 2412S", "Converter_DCDC:Converter_DCDC_TRACO_TMA-15xxS_24xxS_Single_THT", x, y, MPN="Traco TMA 2412S, 1 W, 1 kV isolation", text=(-6, -9))
        rows = pins_by_name(self, "Converter_DCDC:TMA-2412S")
        self.label("+24V", f"{u}.{rows['+VIN']}")
        self.label("GND", f"{u}.{rows['-VIN']}")
        self.label("12V_T", f"{u}.{rows['+VOUT']}")
        self.label("S-", f"{u}.{rows['-VOUT']}")
        r3 = self.r("2k2", x + 33.02, y, fp=R12, mpn="2k2 1 % 0.25 W")
        self.label("12V_T", f"{r3}.1")
        self.label("S-", f"{r3}.2")
        r1 = self.r("1k", x + 53.34, y, 90, "Resistor_SMD:R_2512_6332Metric", "1k 5 % 1 W pulse proof", text=(-3, -4.5))
        f5 = self.add("F", "Device:Polyfuse", "PTC 250 V", "Fuse:Fuse_Bourns_MF-RHT050", x + 73.66, y, 90, number=5, MPN="Littelfuse TRF250-120, 0.12 A hold, 250 V", text=(-3, -5.5))
        self.label("12V_T", f"{r1}.1")
        self.wire(f"{r1}.2", f"{f5}.1")
        d5 = self.add("D", "Device:D_TVS", "SMBJ15CA", "Diode_SMD:D_SMB", x + 91.44, y + 7.62, 90, MPN="SMBJ15CA", text=(2.5, -1))
        self.label("S+", (x + 81.28, y), stub=0, side=(0, -1))
        self.wire(f"{f5}.2", (x + 81.28, y), (x + 91.44, y), (x + 101.6, y))
        self.wire((x + 91.44, y), f"{d5}.{2 if self.at[f'{d5}.2'][1] < self.at[f'{d5}.1'][1] else 1}", first="v")
        self.label("S-", f"{d5}.{1 if self.at[f'{d5}.2'][1] < self.at[f'{d5}.1'][1] else 2}")
        r2 = self.r("1k5", x + 107.95, y, 90, R12, "1k5 1 % 0.25 W", text=(-3, -4.5))
        self.wire((x + 101.6, y), f"{r2}.1")
        o = self.add("U", "Isolator:LTV-817S", "LTV-817S-C", "Package_DIP:SMDIP-4_W9.53mm_Clearance8mm", x + 134.62, y + 2.54, MPN="LTV-817S-C (CTR 200 to 400 %)", text=(-5, -6.5))
        d6 = self.add("D", "Device:D", "1N4148W", SOD, x + 119.38, y + 6.35, 270, MPN="1N4148W", text=(1.2, 0))
        self.wire(f"{r2}.2", (x + 119.38, y), f"{o}.1")
        self.wire((x + 119.38, y), f"{d6}.1", first="v")
        self.wire(f"{d6}.2", (x + 119.38, y + 12.7), (x + 127, y + 12.7), (x + 127, self.at[f"{o}.2"][1]), f"{o}.2")
        self.label("S-", (x + 119.38, y + 12.7), stub=2.54, side=(0, 1))
        r4 = self.r("10k", x + 149.86, y - 7.62, text=(1.2, -0.5))
        c = self.c("10n", x + 157.48, y + 6.35, text=(1.2, -0.5))
        node = (x + 149.86, self.at[f"{o}.4"][1])
        self.wire(f"{o}.4", node, (x + 157.48, node[1]), (x + 162.56, node[1]))
        self.wire(node, f"{r4}.2", first="v")
        self.wire((x + 157.48, node[1]), f"{c}.1", first="v")
        self.label("+3V3", f"{r4}.1")
        self.label("GND", f"{o}.3", f"{c}.2")
        self.label("TOUCH_N", (x + 162.56, node[1]), stub=0, side=(1, 0))
        cin = self.c("4u7", x - 22.86, y + 2.54, fp="Capacitor_SMD:C_1210_3225Metric", mpn="4.7 uF 50 V X7R")
        self.label("+24V", f"{cin}.1")
        self.label("GND", f"{cin}.2")

    def settings(self, x, y):
        self.text(x - 20, y - 14, "Welder settings, two isolated 0 to 10 V outputs. 0 V without firmware.", 2.5)
        self.block = "SETTINGS"
        u = self.add("U", "Converter_DCDC:TMA-2415S", "TMA 2415S", "Converter_DCDC:Converter_DCDC_TRACO_TMA-15xxS_24xxS_Single_THT", x, y, MPN="Traco TMA 2415S, 1 W, 1 kV isolation", text=(-6, -9))
        rows = pins_by_name(self, "Converter_DCDC:TMA-2415S")
        self.label("+24V", f"{u}.{rows['+VIN']}")
        self.label("GND", f"{u}.{rows['-VIN']}")
        self.label("15V_A", f"{u}.{rows['+VOUT']}")
        self.label("GND_A", f"{u}.{rows['-VOUT']}")
        c = self.c("4u7", x + 33.02, y, fp="Capacitor_SMD:C_1210_3225Metric", mpn="4.7 uF 50 V X7R")
        self.label("15V_A", f"{c}.1")
        self.label("GND_A", f"{c}.2")
        r = self.r("1k", x + 50.8, y - 3.81, 90, R12, "1k 1 % 0.25 W", text=(-3, -4.5))
        self.label("15V_A", f"{r}.1")
        self.label("5V_A", f"{r}.2")
        ref = self.add("U", "Reference_Voltage:LM4040DBZ-5", "LM4040-5.0", SOT, x + 73.66, y, 90, MPN="LM4040DIM3-5.0 or better", text=(3, -1))
        self.label("5V_A", f"{ref}.1")
        self.label("GND_A", f"{ref}.2")
        c2 = self.c("100n", x + 93.98, y)
        self.label("5V_A", f"{c2}.1")
        self.label("GND_A", f"{c2}.2")
        c3 = self.c("100n", x + 106.68, y)
        self.label("15V_A", f"{c3}.1")
        self.label("GND_A", f"{c3}.2")
        c4 = self.c("100n", x + 119.38, y)
        self.label("+3V3", f"{c4}.1")
        self.label("GND", f"{c4}.2")
        self.flag("5V_A", x + 134.62, y)
        iy = y + 43.18
        iso = self.add("U", "Isolator:ADuM1200CR", "ISO7720FDR", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", x, iy, MPN="TI ISO7720FDR (outputs low without input supply)", text=(-6, -12))
        for pin, net in {1: "+3V3", 2: "PWM_FEED", 3: "PWM_VOLT", 4: "GND", 5: "GND_A", 6: "PV_A", 7: "PF_A", 8: "5V_A"}.items():
            self.label(net, f"{iso}.{pin}")
        for k, net in enumerate(["PWM_FEED", "PWM_VOLT"]):
            r = self.r("10k", x - 22.86 + 10.16 * k, iy + 27.94)
            self.label(net, f"{r}.1")
            self.label("GND", f"{r}.2")
        self.n["U"] += 1
        u = f"U{self.n['U']}"  # two amplifiers and their supply pins: three symbols, one part
        for k, (inp, out, name) in enumerate([("PF_A", "FEED_OUT", "F"), ("PV_A", "VOLT_OUT", "V")]):
            ox, oy = x + 38.1, iy - 10.16 + 40.64 * k
            r1 = self.r("10k", ox, oy, 90, text=(-3, -4.5))
            c1 = self.c("1u", ox + 10.16, oy + 6.35, mpn="1 uF 25 V X7R", text=(1.2, -0.5))
            r2 = self.r("10k", ox + 20.32, oy, 90, text=(-3, -4.5))
            c2 = self.c("1u", ox + 30.48, oy + 6.35, mpn="1 uF 25 V X7R", text=(1.2, -0.5))
            self.label(inp, f"{r1}.1")
            self.wire(f"{r1}.2", (ox + 10.16, oy), f"{r2}.1")
            self.wire((ox + 10.16, oy), f"{c1}.1", first="v")
            self.part(u, "Amplifier_Operational:TLV2372", "TLV2372", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", ox + 48.26, oy + 2.54, unit=k + 1, MPN="TI TLV2372IDR", text=(-3, -7))
            plus, minus, o = {0: (3, 2, 1), 1: (5, 6, 7)}[k]
            self.wire(f"{r2}.2", (ox + 30.48, oy), f"{u}.{plus}")
            self.wire((ox + 30.48, oy), f"{c2}.1", first="v")
            self.label("GND_A", f"{c1}.2", f"{c2}.2")
            fb1 = self.r("10k", ox + 50.8, oy + 13.97, 90, mpn="10k 0.1 %", text=(-3, 2))
            fb2 = self.r("10k", ox + 40.64, oy + 21.59, mpn="10k 0.1 %", text=(1.2, -0.5))
            mx = ox + 40.64
            self.wire(f"{u}.{minus}", (mx, self.at[f"{u}.{minus}"][1]), (mx, oy + 13.97), f"{fb1}.1")
            self.wire((mx, oy + 13.97), f"{fb2}.1", first="v")
            self.label("GND_A", f"{fb2}.2")
            outx = ox + 60.96
            ry = self.at[f"{u}.{o}"][1]
            self.wire(f"{u}.{o}", (outx, ry), (outx, oy + 13.97), f"{fb1}.2")
            r5 = self.r("100R", ox + 68.58, ry, 90, text=(-3, -4.5))
            self.wire((outx, ry), f"{r5}.1")
            d = self.add("D", "Device:D_Zener", "SMAJ12A", SMA, ox + 81.28, ry + 7.62, 270, MPN="SMAJ12A", text=(2.5, -1))
            self.wire(f"{r5}.2", (ox + 81.28, ry), (ox + 91.44, ry))
            self.wire((ox + 81.28, ry), f"{d}.1", first="v")
            self.label("GND_A", f"{d}.2")
            self.label(out, (ox + 91.44, ry), stub=0, side=(1, 0))
        self.part(u, "Amplifier_Operational:TLV2372", "TLV2372", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", x - 17.78, iy - 30.48 + 81.28, unit=3, MPN="TI TLV2372IDR", text=(3, 0))
        self.group["SETTINGS"].append(u)
        self.label("15V_A", f"{u}.8")
        self.label("GND_A", f"{u}.4")


def pins_by_name(sheet: Sheet, lib: str) -> dict[str, str]:
    out = {}
    for sub in sheet.symbols[lib]:
        if isinstance(sub, list) and sub[0] == "symbol":
            for p in sub:
                if isinstance(p, list) and p[0] == "pin":
                    get = lambda k, p=p: next(e for e in p if isinstance(e, list) and e[0] == k)[1].strip('"')  # noqa: E731
                    out.setdefault(get("name").upper(), get("number"))
    return out


def write(folder: Path) -> Design:
    d = Design().build()
    folder.mkdir(parents=True, exist_ok=True)
    d.write(folder / f"{NAME}.kicad_sch")
    return d

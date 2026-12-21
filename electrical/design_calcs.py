# SPDX-License-Identifier: CERN-OHL-S-2.0
# Copyright (c) 2026 OpenWeld contributors
"""Design calculations for the OpenWeld Weld I/O Supervisor (WIS) electronics.

Every number quoted in electrical/README.md comes from this file. Change a
component value, re-run it and see what happens. That is the point.

    .venv/bin/python electrical/design_calcs.py

Conventions: SI units inside functions. Results are printed in mA / V / kOhm.
"Worst case" combines the tolerances that hurt the property being checked.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

# --------------------------------------------------------------------------
# Component values (edit here)
# --------------------------------------------------------------------------
VS_NOM, VS_MIN, VS_MAX = 12.0, 10.8, 13.5  # isolated DC/DC, unregulated + preload
R1 = 1000.0  # series resistor, sense supply -> sense node S+
R2 = 1500.0  # LED branch resistor
R_PTC_NOM, R_PTC_MAX = 10.0, 20.0  # 250 V telecom PTC, cold resistance
VF_NOM, VF_MIN, VF_MAX = 1.15, 1.0, 1.3  # PC817-class LED at 1..5 mA
R_PRELOAD = 2200.0  # keeps an unregulated DC/DC near its nominal voltage

V_LOGIC = 3.3  # RP2040 IOVDD
VIL_MAX, VIH_MIN = 0.8, 2.0  # RP2040 input thresholds at 3.3 V
R_PULLUP = 10e3  # opto collector pull-up
CTR_MIN_LOW_I = 0.25  # PC817 CTR at ~1 mA, derated for aging (datasheet min 50 % at 5 mA)
V_TOUCH_MAX = 0.8  # S+ node must fall below this for a reliable "dark" LED

V24_NOM, V24_MIN, V24_MAX = 24.0, 20.4, 28.8  # IEC 61131-2 style -15 %/+20 %
R_IN = 3300.0  # field-input LED series resistor
VF_IN = 1.2

I_COIL = 0.030  # force-guided relay coil current at 24 V (check your datasheet)
V_ZENER = 18.0  # coil suppression Zener (in series with the flyback diode)
V_DIODE = 0.9
VDS_RATING = 60.0
RDS_ON = 0.2  # at VGS = 2.5 V

S_HALL = 0.010  # V/A at 5 V (2.5 V +- 2.0 V for +-200 A)
V_HALL_SUP = 5.0
R_TOP, R_BOT = 10e3, 15e3  # ADC divider
C_ADC = 100e-9
ADC_BITS, V_ADC_REF = 12, 3.3

R_PHOTOMOS = 470.0  # PhotoMOS LED series resistor from a GPIO
VF_PHOTOMOS = 1.2
IFT_PHOTOMOS_MAX = 3e-3  # LED trigger current, typical datasheet max


@dataclass
class Line:
    name: str
    value: float
    unit: str
    note: str = ""


def _led_current(vs: float, vf: float, r_ptc: float, rw: float = math.inf) -> tuple[float, float]:
    """Solve node S+ (Vs -R1-R_PTC- S+ ; S+ -> R2+LED ; S+ -> Rw) for LED current.

    Returns (I_LED, V_S+). Assumes the LED conducts (V_S+ > vf).
    """
    r1 = R1 + r_ptc
    g_w = 0.0 if math.isinf(rw) else 1.0 / rw
    # (vs - v)/r1 = (v - vf)/R2 + v*g_w  ->  v * (1/r1 + 1/R2 + g_w) = vs/r1 + vf/R2
    v = (vs / r1 + vf / R2) / (1.0 / r1 + 1.0 / R2 + g_w)
    return max(0.0, (v - vf) / R2), v


def touch_sense() -> list[Line]:
    out: list[Line] = []
    i_on_min = (V_LOGIC - VIL_MAX) / R_PULLUP / CTR_MIN_LOW_I  # LED current to pull GPIO low
    out.append(Line("Opto LED current needed for 'no touch' (GPIO LOW)", i_on_min * 1e3, "mA",
                    f"(3.3-0.8)V/{R_PULLUP/1e3:.0f}k = {(V_LOGIC-VIL_MAX)/R_PULLUP*1e3:.2f} mA collector, CTR>={CTR_MIN_LOW_I:.0%}"))
    i_nom, v_nom = _led_current(VS_NOM, VF_NOM, R_PTC_NOM)
    i_min, _ = _led_current(VS_MIN, VF_MAX, R_PTC_MAX)
    i_max, _ = _led_current(VS_MAX, VF_MIN, 0.0)
    out += [
        Line("LED current, not touching (nominal)", i_nom * 1e3, "mA", "(12-1.15)/(1000+10+1500)"),
        Line("LED current, not touching (worst low)", i_min * 1e3, "mA", "Vs=10.8, VF=1.3, PTC=20"),
        Line("LED current, not touching (worst high)", i_max * 1e3, "mA", "Vs=13.5, VF=1.0, PTC=0"),
        Line("Margin over the needed current (worst)", i_min / i_on_min, "x"),
        Line("V(S+,S-) open circuit, nominal", v_nom, "V", "what a DMM reads at commissioning"),
    ]
    # Touching: the gap is ~0 ohm, the LED branch is shorted.
    rc = 1.0
    v_touch = VS_NOM * (R_PTC_NOM + rc) / (R1 + R_PTC_NOM + rc)
    i_touch_max = VS_MAX / (R1 + 0.0)
    rc_max = V_TOUCH_MAX * R1 / (VS_MAX - V_TOUCH_MAX) - R_PTC_MAX
    out += [
        Line("V(S+,S-) touching (Rc = 1 ohm)", v_touch, "V", "below LED threshold -> I_LED ~ 0"),
        Line("LED current touching", 0.0, "mA", "V(S+) << VF"),
        Line("Touch current through tungsten (worst)", i_touch_max * 1e3, "mA", "13.5 V / 1 k"),
        Line("Max contact resistance still read as TOUCH", rc_max, "ohm", "S+ < 0.8 V at Vs=13.5, PTC=20"),
    ]
    # Minimum welder idle resistance Rw in parallel with the gap.
    def rw_min(vs: float, vf: float, r_ptc: float) -> float:
        v_branch = vf + i_on_min * R2
        i_r1 = (vs - v_branch) / (R1 + r_ptc)
        return v_branch / (i_r1 - i_on_min)

    rw_nom, rw_worst = rw_min(VS_NOM, VF_NOM, R_PTC_NOM), rw_min(VS_MIN, VF_MAX, R_PTC_MAX)
    i_2k, v_2k = _led_current(VS_NOM, VF_NOM, R_PTC_NOM, 2000.0)
    out += [
        Line("Minimum welder idle resistance Rw (nominal)", rw_nom, "ohm"),
        Line("Minimum welder idle resistance Rw (worst case)", rw_worst, "ohm", "commission: require Rw >= 2 k"),
        Line("V(S+,S-) open with Rw = 2 k (acceptance limit)", v_2k, "V", f"I_LED = {i_2k*1e3:.2f} mA"),
    ]
    p_r1 = (VS_MAX / R1) ** 2 * R1
    p_r2 = i_max**2 * R2
    p_pre = VS_MAX**2 / R_PRELOAD
    p_dcdc = VS_MAX * (VS_MAX / R1 + VS_MAX / R_PRELOAD)
    out += [
        Line("Power in R1 (touching, worst)", p_r1 * 1e3, "mW", "use 1 W part (>= 5x margin)"),
        Line("Power in R2 (not touching, worst)", p_r2 * 1e3, "mW", "0.25 W part"),
        Line("Power in preload resistor", p_pre * 1e3, "mW", "0.25 W part"),
        Line("DC/DC output load (worst)", p_dcdc * 1e3, "mW", "1 W module is enough"),
    ]
    for c_uF in (1.0, 10.0, 47.0):
        tau = (R1 + R_PTC_NOM) * c_uF * 1e-6
        # time for S+ to reach the branch voltage needed for 1 mA, from 0 V
        v_need = VF_NOM + i_on_min * R2
        t = -tau * math.log(1 - v_need / v_nom)
        out.append(Line(f"Settle time to 'no touch' with {c_uF:g} uF welder output C", t * 1e3, "ms",
                        "firmware settle window = 30 ms"))
    return out


def field_inputs() -> list[Line]:
    i_nom = (V24_NOM - VF_IN) / R_IN
    i_min = (V24_MIN - VF_IN) / R_IN
    i_max = (V24_MAX - VF_IN) / R_IN
    ic_need = (V_LOGIC - VIL_MAX) / R_PULLUP
    return [
        Line("Field input LED current (24 V nominal)", i_nom * 1e3, "mA", "also the contact wetting current"),
        Line("Field input LED current (20.4 V min)", i_min * 1e3, "mA"),
        Line("Field input LED current (28.8 V max)", i_max * 1e3, "mA"),
        Line("Collector current available (CTR 50 %, min)", 0.5 * i_min * 1e3, "mA",
             f"needed {ic_need*1e3:.2f} mA -> {0.5*i_min/ic_need:.0f}x margin"),
        Line("Power in input resistor (max)", i_max**2 * R_IN * 1e3, "mW", "0.5 W part"),
    ]


def relay_drivers() -> list[Line]:
    vds_peak = V24_MAX + V_ZENER + V_DIODE
    vds_diode_only = V24_MAX + V_DIODE
    return [
        Line("Relay coil current (24 V)", I_COIL * 1e3, "mA", "typical force-guided relay, ~0.7 W"),
        Line("MOSFET conduction loss", I_COIL**2 * RDS_ON * 1e3, "mW"),
        Line("Drain peak at turn-off, diode only", vds_diode_only, "V", "slow release"),
        Line("Drain peak at turn-off, diode + 18 V Zener", vds_peak, "V",
             f"{vds_peak/VDS_RATING:.0%} of a 60 V MOSFET; faster release"),
        Line("Gate pull-down current at 3.3 V (100 k)", V_LOGIC / 100e3 * 1e6, "uA"),
    ]


def hall_current() -> list[Line]:
    k = R_BOT / (R_TOP + R_BOT)
    lsb_pin = V_ADC_REF / (2**ADC_BITS - 1)
    lsb_sensor = lsb_pin / k
    a_per_lsb = lsb_sensor / S_HALL
    r_th = R_TOP * R_BOT / (R_TOP + R_BOT)
    fc = 1 / (2 * math.pi * r_th * C_ADC)
    zero_code = V_HALL_SUP / 2 * k / V_ADC_REF * (2**ADC_BITS - 1)
    code_200 = (V_HALL_SUP / 2 + 200 * S_HALL) * k / V_ADC_REF * (2**ADC_BITS - 1)
    code_m200 = (V_HALL_SUP / 2 - 200 * S_HALL) * k / V_ADC_REF * (2**ADC_BITS - 1)
    att_20k = 1 / math.sqrt(1 + (20e3 / fc) ** 2)
    return [
        Line("Divider ratio k = 15k/(10k+15k)", k, ""),
        Line("Pin voltage with sensor output at the 5 V rail", V_HALL_SUP * k, "V", "< 3.3 V: ADC pin protected"),
        Line("ADC LSB at the pin", lsb_pin * 1e3, "mV"),
        Line("ADC LSB at the sensor output", lsb_sensor * 1e3, "mV"),
        Line("Current per LSB", a_per_lsb, "A/LSB", f"= {a_per_lsb*10:.3f} dA/LSB"),
        Line("Zero-current ADC code", zero_code, "code"),
        Line("ADC code at +200 A / -200 A", code_200, "code", f"-200 A -> {code_m200:.0f}"),
        Line("Arc-on threshold 10 A in LSB", 10 / a_per_lsb, "LSB"),
        Line("Thevenin resistance of divider", r_th / 1e3, "kOhm"),
        Line("RC filter corner frequency", fc, "Hz", f"tau = {r_th*C_ADC*1e3:.2f} ms"),
        Line("Attenuation of 20 kHz inverter ripple", 20 * math.log10(att_20k), "dB"),
        Line("Divider load on the sensor output", V_HALL_SUP / (R_TOP + R_BOT) * 1e3, "mA"),
    ]


def arc_voltage() -> list[Line]:
    k = R_BOT / (R_TOP + R_BOT)
    g = 5.0 / 100.0  # transducer: 0..100 V -> 0..5 V
    lsb = V_ADC_REF / (2**ADC_BITS - 1) / k / g
    return [
        Line("Arc voltage per LSB (0-100 V -> 0-5 V transducer)", lsb, "V/LSB"),
        Line("Code at 100 V", 100 * g * k / V_ADC_REF * (2**ADC_BITS - 1), "code"),
    ]


def photomos() -> list[Line]:
    i = (V_LOGIC - VF_PHOTOMOS) / R_PHOTOMOS
    return [
        Line("PhotoMOS LED current from GPIO", i * 1e3, "mA", f"{i/IFT_PHOTOMOS_MAX:.1f}x the 3 mA trigger max"),
    ]


def power_budget() -> list[Line]:
    loads = [
        ("K1 or K2 coil (never both)", 0.030 * 24),
        ("Stack light, 4 segments on (worst)", 4 * 0.030 * 24),
        ("8 field opto inputs", 8 * (V24_NOM - VF_IN) / R_IN * 24),
        ("Touch-sense DC/DC (in, 70 % eff.)", 0.26 / 0.7),
        ("5 V buck: Pico + Hall sensor (in, 85 % eff.)", (0.15 + 0.10) / 0.85),
        ("Safety relay module (typ.)", 2.5),
        ("PhotoMOS LEDs (from 3.3 V, negligible)", 0.0),
    ]
    out = [Line(name, p, "W") for name, p in loads]
    total = sum(p for _, p in loads)
    out.append(Line("TOTAL on the cell 24 V supply", total, "W", f"= {total/24*1e3:.0f} mA; choose a 24 V 1.5 A (36 W) PSU"))
    return out


SECTIONS = {
    "Touch sense": touch_sense,
    "24 V field inputs": field_inputs,
    "K1/K2 relay drivers": relay_drivers,
    "Hall current input": hall_current,
    "Arc voltage (optional)": arc_voltage,
    "PhotoMOS outputs to PAROL6": photomos,
    "24 V power budget": power_budget,
}


def all_results() -> dict[str, list[Line]]:
    return {name: fn() for name, fn in SECTIONS.items()}


def main() -> None:
    for section, lines in all_results().items():
        print(f"\n== {section} ==")
        for ln in lines:
            print(f"  {ln.name:<58} {ln.value:>10.3f} {ln.unit:<6} {ln.note}")


if __name__ == "__main__":
    main()

# OW-ISO A · Isolated output fixture

[KiCad project](OW-ISO.kicad_pro) · [Schematic](OW-ISO.pdf) · [Layer plots](layout.pdf) · [Parts](parts.csv) · [DC results](dc-study.json)

**Bench review only. Do not connect this prototype to a welder, torch, contactor, safety circuit or machine.** The selected iWave architecture uses a separately engineered PROFINET controller. This fixture permits low-voltage tests of two digital request signals. OW-MON is input-only and supplies neither request.

The 79 × 54 mm layout has two copper layers and two independent floating outputs J2 and J3. The provisional fixture input J1 carries 3.3 V, request A, request B and logic return in that order. Use the schematic and the [interface register](../cabinet/schedule.csv) to review these assignments. No hardware was built or energized.

## Circuit study

R1 and R4 pull idle inputs low. R2 and R5 feed the driver gates through 4.7 kΩ. Q1 and Q2 switch the relay LEDs and R3 and R6 limit LED current. Q3 and Q4 shunt the opposite gate when a request is high. The two signal pairs have no common output return. These solid-state contacts have leakage. They provide no force-guided feedback.

| A | B | Expected steady-state LED drive |
|---|---|---|
| Low or open | Low or open | Neither |
| High | Low or open | A |
| Low or open | High | B |
| High | High | Neither, assuming both shunts operate |

**A high request can become active when the other input opens.** A failed-open Q3 also leaves A active with both requests high. No diagnostic circuit detects that failure. Simultaneous transitions can create pulses. The design has no guaranteed break-before-make delay, independent enable, watchdog or output feedback. No use as K1/K2, no arc authorization and no safety claim.

U1/U2 use the [Panasonic AQY212EH](https://industry.panasonic.com/global/en/products/control/relay/photomos/number/aqy212eh) DIP4 pin convention, with the LED on 1–2 and the switch on 3–4. The [package diagram](https://datasheet.octopart.com/AQY212EH-Panasonic-datasheet-8859147.pdf) and [Diodes DMG2302UK data](https://www.diodes.com/datasheet/download/DMG2302UK.pdf) inform the custom footprints. Verify physical pin numbering, device revision and land patterns before procurement.

At the proposed 3.3 V ±5% fixture rail, 270 Ω ±1% and 1.5 V LED drop, the simple low-end current estimate is about 6.0 mA before wiring and transistor losses. The high-rail upper estimate with zero forward drop is 13.0 mA. The manufacturer's recommended LED range is 5–30 mA. These calculations are for screening only. Confirm thresholds and tolerances over temperature.

## Checking the design

From this directory, run `python3 check.py` with KiCad CLI 10 and ngspice on the path. It updates the reports and PDFs. The optional generator `python3 generate.py` recreates schematic, layout, parts and symbol/footprint libraries, overwriting their current contents. Preserve manual edits before regeneration. The project and custom clearance rule are separate inputs.

- [Electrical checks](erc.rpt) and [layout and parity checks](drc.rpt) completed without findings using KiCad 10.0.9. The local installation logged a missing system API schema at startup. The CLI returned success and exported the connectivity. Custom symbols use passive pins. ERC cannot verify semiconductor behavior, footprint mechanics or isolation rating.
- A 5.5 mm geometric keep-away separates the output nets from other nets. A temporary 7 mm negative control triggered clearance errors. This is a layout constraint only. No high-voltage insulation qualification is implied.
- The script derives connectivity from the schematic and runs 27 static combinations of high, low and disconnected inputs at three supplies in ngspice 42. A 28th case models Q3 open. It demonstrates unintended LED drive. The models are idealized switches and generic input diodes, with no simulation of optical transfer, contact timing, load, transient immunity or PCB parasitics.
- Use only a separate, current-limited, low-voltage resistive indicating load in a qualified bench evaluation. Confirm open-wire, single-fault, power sequencing, overlap, leakage, noise and thermal behavior before considering further integration. No production files or approval are implied.

# Arc One cell engineering studies

[System architecture](../../../docs/build/11-cell-review.md) · [Equipment](equipment.csv) · [Board BOM](board-bom.csv) · [Interfaces](interfaces.pdf) · [Safety requirements](functions.csv)

**Bench review only.** All custom boards are unbuilt. They belong to independent low-voltage test setups. They provide no safe stop function, rated insulation claim, welder enable or field power distribution. The [homing hold](../pilot/cabinet/README.md) remains open.

| Board | Design | Outputs |
|---|---|---|
| OW-PD2 A | [Project](OW-PD2/OW-PD2.kicad_pro) · [Schematic](OW-PD2/OW-PD2.pdf) · [Drive study](../../../docs/build/13-drive-bench.md) | [Harness](OW-PD2/harness.csv) · [Review plots](OW-PD2/review-plots.zip) |
| OW-LAT A | [Project](OW-LAT/OW-LAT.kicad_pro) · [Schematic](OW-LAT/OW-LAT.pdf) · [Firmware](../../../firmware/latch/) | [Harness](OW-LAT/harness.csv) · [Review plots](OW-LAT/review-plots.zip) |
| OW-RX4 A | [KiCad project](OW-RX4/OW-RX4.kicad_pro) · [schematic](OW-RX4/OW-RX4.pdf) · [copper](OW-RX4/layers.pdf) | [Parts](OW-RX4/parts.csv) · [pin table](OW-RX4/pins.csv) · [review Gerbers and drills](OW-RX4/review-plots.zip) |
| OW-SUP A | [KiCad project](OW-SUP/OW-SUP.kicad_pro) · [schematic](OW-SUP/OW-SUP.pdf) · [copper](OW-SUP/layers.pdf) | [Parts](OW-SUP/parts.csv) · [pin table](OW-SUP/pins.csv) · [review Gerbers and drills](OW-SUP/review-plots.zip) |

## Encoder instrument · OW-RX4

The 70 × 100 mm board is a four-channel differential receiver for the independent [Pico recorder](../../../firmware/recorder/). It assumes two incremental quadrature sources with complementary differential line outputs. The design has no interface for raw 24 V, single-ended open collector or analog sine/cosine scales. Confirm the particular encoder technology before fabrication.

- U1–U4 are [TI ISO1430DWR](https://www.ti.com/lit/ds/symlink/iso1430.pdf) in DW-16. The receiver-enable, driver-enable and driver data inputs are tied low. The board does not transmit. Each domain has local 100 nF bypass per device. The top-side differential traces fan out to the connector pair. The two inner layers are separate ground and supply pours with a gap between the logic and field domains. The four field channels share a reference.
- J1–J4 represent X phase A, X phase B, Y phase A and Y phase B. On each, pin 1 is the inverting bus input, pin 2 non-inverting and pin 3 the field common. J5–J8 pin 1 is the corresponding logic output through 33 Ω, pin 2 logic return. The proposed recorder assignments are GP2–GP5 in that order. J9 is logic 3.3 V and return, J10 is an independently supplied field 5 V and return. This layout provides no isolated power converter. Power budget, common mode, transients, shielding, connector protection and cable loading require measurement.
- R5–R8 are **DNP** 120 Ω placeholders. Authorize termination only for the actual cable topology. The 7I95T differential inputs already present about 120 Ω. Do not parallel the two receiver paths without a qualified distribution design. The recorder is for a separate fixture or buffered source. The controller does not need this board in its motor feedback path.
- An open or idle differential pair can read high. A steady bit pattern cannot establish continuity. This design does not condition exposure strobes, gate signals or test load witnesses on GP6–GP9. Verify these separately. Test disconnected, shorted, inverted and stationary encoders with inert equipment. Characterize settling and phase errors before metrology.

## WIS bench carrier · OW-SUP

This 104 × 90 mm board integrates the existing input harness, Pico sockets, three 10 kΩ / 15 kΩ / 100 nF measurement networks and logic test points. J1/J2 retain the [OW-MON harness positions](../pilot/monitor/harness.csv). J3.1 and J4.1 correspond to physical pins 1 and 40 of an original [Pico](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf). J6 is a conditioned touch test input, and J7 provides logic probes. J8, J9 and J10 are for independently isolated 0–5 V bench stimuli representing voltage, Hall supply and current. The nominal ADC input at 5 V is 3 V. No arc, welder remote, field voltage or unconditioned signal is permitted. The board has no overvoltage or back-power protection. Review source impedances, shared returns, power sequencing and the 3.3 V budget before bench use.

R1 and R2 are **DNP disconnects**. Leave them open. J5 is reserved and must remain disconnected. [Dedicated diagnostic firmware](../../../firmware/supervisor_bench/) keeps every external GPIO as an input. It runs the existing WIS state machine against the sampled inputs. Prefix a USB diagnostic line with `SIM `, for example `SIM STATUS`. Replies start with `BENCH`. Trigger and sense requests exist only in software. USB may block. Do not use the historical actuator sketch on this carrier. The OW-ISO fixture remains separate, with its [documented open-shunt failure](../pilot/outputs/README.md).

The firmware was cross-linked using the same RP2040 SDK and GNU Arm 10.3.1 as the [recorder](../../../docs/build/10-feedback-bench.md). With PICO_SDK_PATH set, build with `cmake -S firmware/supervisor_bench -B build/sup` and `cmake --build build/sup`. Host tests exercise all 256 input masks, ADC conversion, command filtering and a simulated trigger followed by a latched door fault. These tests do not exercise physical signals.

## Reproduction and limits

From the repository root, `python hardware/arc_one/cell/boards.py` regenerates the RX4 and SUP projects and libraries, overwriting local edits. Follow with `python hardware/arc_one/cell/review.py` to fill zones and export the reports and plots. Use KiCad CLI 10.0.9. [RX4 DRC](OW-RX4/drc.rpt), [RX4 ERC](OW-RX4/erc.rpt), [SUP DRC](OW-SUP/drc.rpt) and [SUP ERC](OW-SUP/erc.rpt) report zero violations and the boards have no unrouted or mismatched nets. A temporary 9 mm negative control tripped the RX4 field-to-logic rule. The 6 mm layout rule has no isolation qualification. The relocatable CLI logged a missing system API schema at startup but completed the checks. Custom pin types and default exclusions limit ERC and DRC coverage. No stackup, impedance, EMC, fault tolerance, creepage certification or as-built verification is implied. DNP designations are in the parts tables. Review plots include pads and paste for unpopulated parts. Do not send the plots to production.

For PD2 and LAT, follow the [drive bench guide](../../../docs/build/13-drive-bench.md).

Run `python -m pytest tests/test_cell.py` to check the exported pin maps against the firmware, instrument harness and receiver truth table. The schematic uses labelled nets. The new design generators are Apache-2.0 and the OpenWeld electronics are CERN-OHL-S-2.0.

## Alarm and synthetic exposure fixtures

See the [dry replay guide](../../../docs/build/14-dry-acceptance.md) for [OW-EA4](OW-EA4/) and [OW-SIM](OW-SIM/), the new B20 mounting plate, B22 harness, circuit sweep and firmware. OW-SIM is a separate **output** board for the OW-LAT recorder only. Both carry a Pico but require different firmware. Keep the 5 V EA4 fixture completely separate. The [updated interface schedule](interfaces.pdf) splits the candidate host and control supplies.

## E24 terminal and inspection studies

[OW-CAB2](OW-CAB2/OW-CAB2.kicad_pro) is an editable allocation drawing for 32 signal positions. It maps the command and A/B feedback subset of [interfaces.csv](interfaces.csv) to the lower rail in [CAB2 STEP](../../../cad/arc_one/extension/CAB2.step). Use [terminals.csv](CAB2/terminals.csv) for the tags. Each three-node net represents a proposed signal path. Drive endpoints are logical placeholders. Signal levels, shield and return continuity, high-speed terminal suitability and cable ratings remain open. No drive interface, mains or protective circuit is released.

[OW-B22](OW-B22/OW-B22.kicad_pro) is a pair of identical passive 64 × 98 mm breakout cards for examining a detached B22 harness. J3–J7 represent cable ends and J13–J17 represent corresponding probe points. Each pin 1 stays independent to expose crossed returns. J7 carries GRAY4 before GRAY3. No powered connection is intended. Review connector gender, pin numbering, 2.54 mm pitch and 1 mm drill fit. The common board template has four copper layers. Only the front carries traces here. The schematic, board, [review plots](OW-B22/review-plots.zip) and [placement drawings](../../../cad/arc_one/extension/E24.pdf) are preliminary.

Run the following at the project root using KiCad CLI 10.0.9. The Python generators overwrite their derived files. The shell check reruns ERC, DRC and schematic parity without saving the boards. Inspect the ignored checks in each report. The relocated CLI warned about a missing API schema while successfully exporting and checking the projects.

```bash
python -m tools.terminal_review
python -m hardware.arc_one.cell.signal_sheet
python -m hardware.arc_one.cell.breakout
bash hardware/arc_one/cell/verify.sh
python -m pytest tests/test_extension.py
```

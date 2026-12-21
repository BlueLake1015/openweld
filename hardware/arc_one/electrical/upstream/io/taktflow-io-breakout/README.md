# TaktFlow I/O breakout

![Angled render](renders/angle.png)

A small board for connecting a 3.3 V microcontroller (ESP32, Pico, STM32 and others) to field wiring:

- **4 isolated 24 V digital inputs.** TLP290-4 optocoupler with AC inputs, so COM can go to +24 V (NPN sensors) or 0 V (PNP sensors).
- **2 current-clamp (CT) inputs.** For current-output clamps such as 100 A : 50 mA. They use a 33 ohm burden biased to mid-supply, with an RC filter into the ADC.
- **RS485 (Modbus RTU).** MAX3485 at 3.3 V with an SM712 surge clamp and a 120 ohm termination you turn on with a solder bridge.

It has the same circuits, values and reference designators as the input section of the [TaktFlow](https://tfcmms.com) Link, a machine-monitoring board, so it also serves as a bench test for that section.

> **Status: rev A, not built yet.** The design passes DRC with no errors, but no boards have been made or tested. Bring-up results will go here once they are.

70 x 40 mm, 2 layers, 4 x M3 holes. Pluggable 3.81 mm terminals on one edge and a 1x12 2.54 mm header on the other. Every SMD part is 0603 or larger with hand-solder pads.

| Top | Bottom |
|---|---|
| ![Top](renders/top.png) | ![Bottom](renders/bottom.png) |

## Header pinout (J8)

| Pin | Signal | Direction | Notes |
|---|---|---|---|
| 1 | GND | | |
| 2 | 3V3 | in | About 3 mA idle, up to 40 mA while RS485 transmits |
| 3 | DI1 | out | Open collector with 10k pull-up to 3V3. **Low = input on** |
| 4 | DI2 | out | as DI1 |
| 5 | DI3 | out | as DI1 |
| 6 | DI4 | out | as DI1 |
| 7 | CT1 | out | Analog, sits at 1.65 V, swings ±1.65 V at full scale. Use an ADC pin |
| 8 | CT2 | out | as CT1 |
| 9 | TX | in | UART TX from the MCU into MAX3485 DI |
| 10 | RX | out | MAX3485 RO to the MCU UART RX |
| 11 | DE | in | High = transmit, low = receive. 10k pull-down, so the bus is released at reset |
| 12 | GND | | |

## Terminals

| Block | Pins |
|---|---|
| J4, 24 V inputs | DI1, DI2, DI3, DI4, COM |
| J5, CT clamps | CT1, BIAS, CT2, BIAS (each clamp goes between its CT pin and a BIAS pin) |
| J6, RS485 | A, B, GND |

## Numbers worth knowing

- **Digital inputs:** about 5 mA at 24 V through 4.7k 0.5 W (1206). They switch reliably from about 10 V and are fine up to 30 V. The opto LEDs are back to back, so polarity doesn't matter.
- **Isolation:** the 24 V side (the area under J4 and the left half of U8) has no ground pour, and field nets keep 0.5 mm clearance. The input side and the MCU side share nothing except the optocoupler.
- **Current clamps:** 33 ohm burden with 1.65 V of headroom each way is ±50 mA peak, about 35 mA rms. With a 100 A : 50 mA (2000:1) clamp that is about **70 A rms full scale**. Use a clamp with a current output, not a voltage-output (333 mV) type.
- **RS485:** bridge **JP1 (TERM)** with solder only on the boards at the two ends of the bus.

## Making one

**Easiest:** order bare boards straight from the [PCBWay shared project page](https://www.pcbway.com/project/shareproject/TaktFlow_I_O_Breakout_isolated_24_V_inputs_current_clamps_and_RS485_for_ESP32_a6503f68.html) (gerbers already uploaded).

Or use the `fab/` folder, which has everything to order the board anywhere:

- `taktflow-io-breakout-gerbers.zip`: upload this as the PCB. 2 layers, 1.6 mm, any colour.
- `taktflow-io-breakout-bom.csv` and `taktflow-io-breakout-cpl.csv`: for factory assembly (JLCPCB format, LCSC part numbers).

Every part is also easy to hand solder. Order the parts from LCSC using the BOM; the part numbers are in it.

| Ref | Part | LCSC |
|---|---|---|
| U8 | TLP290-4 (GB) | C39031 |
| U9 | MAX3485ESA | C18148 |
| D5 | SM712 | C7420375 |
| R23-R26 | 4.7k 0.5 W 1206 | C2120447 |
| R27-R30, R33, R34, R37 | 10k 0603 | C25804 |
| R31, R32 | 33R 0603 | C23140 |
| R35, R36 | 1k 0603 | C21190 |
| R38 | 120R 0603 | C22787 |
| C35 | 10uF 0603 | C96446 |
| C36-C38 | 100nF 0603 | C14663 |
| J4 / plug | Phoenix MC 1,5/5-G-3,81 / 1803604 | C480548 / C480513 |
| J5 / plug | Phoenix MC 1,5/4-G-3,81 / 1803594 | C480536 / C480512 |
| J6 / plug | Phoenix MC 1,5/3-G-3,81 / 1803581 | C480530 / C480511 |
| J8 | 1x12 2.54 mm pin header | C2840012 |

The plugs (screw sides) are not on the board BOM; order them with the parts.

### Fitting and testing order

1. **3V3 first.** Fit C38 and J8. Power 3V3 from a bench supply with a current limit of 50 mA and check it draws almost nothing.
2. **Digital inputs.** Fit R27-R30, then U8, then R23-R26, then J4. With the board powered, each DI pin on J8 should read 3.3 V. Put 24 V between a DI terminal and COM, either way round, and that pin should drop below 0.4 V.
3. **Current clamps.** Fit R33, R34 and C35 and check BIAS reads 1.65 V. Then fit R31, R32, R35, R36, C36, C37 and J5. CT1 and CT2 should both sit at 1.65 V with no clamp connected.
4. **RS485.** Fit R37, U9, D5, R38 and J6. With DE low, A and B should float, with no drive. Bridge JP1 only if this board is at the end of the bus.

`examples/esp32_io_test/` is an Arduino sketch that prints all four inputs, both clamp currents, and a Modbus read from an RS485 device.

## Files

| Path | What |
|---|---|
| `taktflow-io-breakout.kicad_*` | KiCad 10 project: schematic, board, rules |
| `taktflow-io-breakout-schematic.pdf` | Schematic as a PDF |
| `fab/` | Gerbers + drill (zip), BOM and placement (CPL) |
| `renders/` | Board renders |
| `examples/esp32_io_test/` | Arduino test sketch for an ESP32 |

## Licence

Hardware: [CERN-OHL-P-2.0](LICENSE) (permissive). The example sketch is public domain. The TaktFlow name and logo are not covered by the licence; if you sell your own boards, remove them.

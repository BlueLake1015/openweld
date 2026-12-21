<!-- SPDX-License-Identifier: CERN-OHL-S-2.0 -->
# WIS pin assignment and connectors

![Pico pinout](schematics/wis_pinout.svg)

The machine-readable version of this table is [`netlist.csv`](netlist.csv). The
firmware pin constants are in [`weld_supervisor.ino`](../firmware/weld_supervisor/weld_supervisor.ino)
(`namespace pin`). If you change a pin, change all three.

## GPIO table

| GPIO | Pico pin | Signal | Dir | Active | Circuit | Connector | Meaning when active |
|---|---|---|---|---|---|---|---|
| GP2 | 4 | SAFE_FB | in | LOW | 24 V opto | X1.4 | 24V_SAFE present (safety relay closed) |
| GP3 | 5 | KEY_LIVE | in | LOW | 24 V opto | X2.2 | key switch in LIVE |
| GP4 | 6 | DOOR | in | LOW | 24 V opto | X2.3 | door closed |
| GP5 | 7 | GAS | in | LOW | 24 V opto | X2.4 | gas pressure OK |
| GP6 | 9 | FUME | in | LOW | 24 V opto | X2.5 | fume extractor running |
| GP7 | 10 | K1_FB | in | LOW | 24 V opto | X2.7 | K1 released (NC 41-42 closed) |
| GP8 | 11 | K2_FB | in | LOW | 24 V opto | X2.8 | K2 released (NC 41-42 closed) |
| GP9 | 12 | TOUCH_N | in | LOW | touch opto U6 | X6 | opto LED lit = **not** touching |
| GP10 | 14 | K1_DRV | out | HIGH | MOSFET Q1 | X3.2 | weld trigger relay K1 on |
| GP11 | 15 | K2_DRV | out | HIGH | MOSFET Q2 | X3.4 | touch-sense relay K2 on |
| GP12 | 16 | LAMP_G | out | HIGH | MOSFET Q3 | X4.2 | green: ready |
| GP13 | 17 | LAMP_A | out | HIGH | MOSFET Q4 | X4.3 | amber: key in DRY |
| GP14 | 19 | LAMP_B | out | HIGH | MOSFET Q5 | X4.4 | blue: trigger on |
| GP15 | 20 | LAMP_R | out | HIGH | MOSFET Q6 | X4.5 | red: fault / chain open |
| GP16 | 21 | PLC_TOUCH | out | HIGH | PhotoMOS U7 | X5.1-2 | PAROL6 IN1 = touch |
| GP17 | 22 | PLC_ARC | out | HIGH | PhotoMOS U8 | X5.3-4 | PAROL6 IN2 = arc OK |
| GP26 | 31 | I_ARC | ADC0 | - | 10k/15k + 100 nF | X7.3 | Hall output |
| GP27 | 32 | HALL_5V | ADC1 | - | 10k/15k + 100 nF | X7.1 | Hall supply (ratiometric reference) |
| GP28 | 34 | V_ARC | ADC2 | - | 10k/15k + 100 nF | X8.3 | arc voltage (optional) |
| GP0/GP1 | 1/2 | UART0 | - | - | debug header J1 | J1 | spare |
| GP18-22 | 24-29 | spare | - | - | - | - | for extensions (wire feeder, second sensor) |

Why these choices:

* **Inputs are active LOW.** The opto transistor pulls the pin down when the
  field contact is closed. With a broken wire, a missing 24 V supply or an
  unplugged connector, every input reads HIGH, which means "open". For each of
  them "open" is the unsafe or "not OK" value, so a wiring fault can only stop
  the cell, never enable it.
* **Outputs are active HIGH** into a MOSFET gate with a 100 kΩ pull-down. The
  RP2040 GPIOs are inputs during reset and boot, and the sketch writes LOW
  before switching a pin to output. Every load is therefore OFF until the
  firmware explicitly turns it on.
* **ADC pins GP26-28 are NOT 5 V tolerant.** Each one sits behind a 0.6
  divider, so a 5 V signal becomes 3.0 V at the pin.
* The two relay drivers (GP10/GP11) are not adjacent to the PhotoMOS outputs.
  A solder bridge between neighbouring pads therefore cannot connect a relay
  to a signal output. Check for bridges anyway (commissioning test C8).

## Connectors on the WIS board

Wire colours follow IEC 60204-1 practice: DC control is dark blue, protective
earth is green-yellow. The colours of 0 V and of the sense leads are a
house convention, so label every wire end with ferrule markers.

### X1: power in (5.08 mm pluggable)

| Pin | Signal | From / to | Wire | Colour |
|---|---|---|---|---|
| 1 | +24V | cell 24 V PSU, via F1 2 A slow-blow on the board | 0.75 mm² (AWG 18) | dark blue |
| 2 | 0V | cell 24 V PSU 0 V (bonded to PE at the PSU) | 0.75 mm² | blue/white |
| 3 | PE | PE bar | 1.5 mm² (AWG 16) | green-yellow |
| 4 | 24V_SAFE | safety relay KS terminal 14 | 0.75 mm² | dark blue, marker "SAFE" |

### X2: field inputs (10 pole)

| Pin | Signal | From / to | Wire | Colour |
|---|---|---|---|---|
| 1 | +24V_OUT (F6 0.5 A) | common of the contacts on pins 2-5 | 0.5 mm² (AWG 20) | dark blue |
| 2 | KEY_LIVE | S1 key switch, contact block 23-24 (closed in LIVE) | 0.5 mm² | dark blue |
| 3 | DOOR | S2 door switch, aux NO (closed when the door is shut); without a door, link to pin 1 | 0.5 mm² | dark blue |
| 4 | GAS | gas pressure switch (closes on pressure); without one, link to pin 1 | 0.5 mm² | dark blue |
| 5 | FUME | fume extractor run contact / current relay | 0.5 mm² | dark blue |
| 6 | +24V_OUT | common of the contacts on pins 7-8 | 0.5 mm² | dark blue |
| 7 | K1_FB | K1 contact 41-42 (NC) | 0.5 mm² | dark blue |
| 8 | K2_FB | K2 contact 41-42 (NC) | 0.5 mm² | dark blue |
| 9-10 | 0V | spare returns | 0.5 mm² | blue/white |

### X3: relay coil chains (K1, K2 on DIN-rail sockets)

| Pin | Signal | Route | Wire |
|---|---|---|---|
| 1 | 24V_SAFE_OUT (F3 0.5 A) | -> S1 key 13-14 -> K2 31-32 -> K1 A1 | 0.5 mm² dark blue |
| 2 | K1_A2 | K1 A2 -> Q1 drain | 0.5 mm² dark blue |
| 3 | +24V_K2 (F4 0.5 A) | -> K1 31-32 -> K2 A1 | 0.5 mm² dark blue |
| 4 | K2_A2 | K2 A2 -> Q2 drain | 0.5 mm² dark blue |

Fit the suppressor (1N4007 + 18 V Zener, see `relay_interlock.svg`) **at the
relay socket**, across A1-A2. Many sockets accept a plug-in module.

### X4: stack light

| Pin | Signal | Wire |
|---|---|---|
| 1 | +24V (F7 1 A), lamp common | 0.5 mm² dark blue |
| 2 / 3 / 4 / 5 | GREEN / AMBER / BLUE / RED (MOSFET drains) | 0.5 mm² |

### X5: PAROL6 I/O (PhotoMOS contacts, potential-free)

| Pin | Signal | PAROL6 terminal | Wire |
|---|---|---|---|
| 1 | TOUCH contact A | HV_SEL | 0.5 mm² twisted pair |
| 2 | TOUCH contact B | IN1 | |
| 3 | ARC contact A | HV_SEL | 0.5 mm² twisted pair |
| 4 | ARC contact B | IN2 | |

Feed the PAROL6 HV_SEL/GND_SEL rails from the cell 24 V supply. This is the
"isolated supply" wiring in the PAROL6 docs. The PAROL6 inputs need 12-50 V.

### X6: touch sense (ISOLATED, up to 100 V+ during faults)

| Pin | Signal | To | Wire |
|---|---|---|---|
| 1 | S+ | K2 13; K2 14 -> **WORK** lead lug (welder +, DCEN) | 1.0 mm² H07V-K (450/750 V), marker "S+ WORK" |
| 2 | S- | K2 23; K2 24 -> **TORCH** power lead lug (welder -) | 1.0 mm² H07V-K, marker "S- TORCH" |

Keep ≥ 6 mm clearance and creepage between X6 and every other terminal. Use a
terminal block rated for ≥ 300 V.

### X7: Hall current transducer

| Pin | Signal | Wire |
|---|---|---|
| 1 | +5V_HALL | shielded 3 × 0.25 mm² (LiYCY) |
| 2 | 0V | |
| 3 | HALL_OUT | |
| 4 | shield | connect at the WIS end only (to 0V) |

### X8: arc voltage transducer (optional)

| Pin | Signal | Wire |
|---|---|---|
| 1 | transducer supply (per transducer: +24V or ±15 V) | shielded 3 × 0.25 mm² |
| 2 | 0V | |
| 3 | V_OUT (0-5 V) | |
| 4 | shield | at the WIS end only |

### External wiring (not on the WIS board)

| From | To | Wire | Notes |
|---|---|---|---|
| S0 E-stop 11-12 / 21-22 | KS CH1 / CH2 loops | 0.75 mm² dark blue | two separate channels, never share a conductor |
| S2 door 11-12 / 21-22 (opt.) | in series with the S0 channels | 0.75 mm² | positive-opening contacts |
| S3 reset (NO) + KM1 mirror 21-22 | KS reset/feedback loop | 0.75 mm² | |
| KS 23-24 | PAROL6 E-STOP input, in series with the robot's own button | 0.5 mm² twisted pair | the PAROL6 E-stop is NC; an open contact = stop |
| K1 13-14 + 23-24 (in series) | welder remote socket, torch-switch pins (see the welder manual) | 2 × 0.5 mm² shielded, ≥ 300 V insulation | dry contact; check the welder's trigger voltage/current (C10) |
| welder (-) | torch power cable | per welder rating (25-35 mm² for 160-200 A) | |
| welder (+) | work clamp on the fixture | same as the torch lead | **never** to the robot base |
| cell frame, robot base, WIS enclosure | PE bar | 2.5-6 mm² green-yellow | the welding circuit itself stays floating |

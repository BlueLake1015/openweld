# Industrial Digital I/O Controller (IOCT)

IOCT is a small PLC-style I/O module: four 12–24 V field inputs, each read
through an optocoupler with a switching threshold, and four photo-MOSFET relay
outputs (Omron G3VM-61VY4) that switch a load from the field supply or act as
dry contacts. It is for experiments that read sensors and drive valves,
contactors or lamps on a 24 V field supply. The bus E-stop turns every output
off in hardware.

**Board:** S, 70 × 100 mm, 2 layers · **MCU:** Arduino Nano ·
**Generation:** G3 · details in [`slice.yaml`](slice.yaml)

**Site:** [schematic, board renders, fab outputs and case](https://feastorg.github.io/hardware/Slice_IOCT/)

## Connections

All three terminal blocks sit on the front edge, bottom to top. The pin legend
for all three is on the top silkscreen along the top edge, and J2 and J3 carry
a `1` at their pin 1 end.

| Ref | Label on the board | What it carries |
| --- | --- | --- |
| J1 | J1 PWR | pin 1: +24 V field supply in; pin 2: 0 V of the field supply |
| J2 | J2 OUT | per output, three terminals: `OUTx-`, `OUTx+`, `VF` (pins 1–3 for OUT1, 4–6 OUT2, 7–9 OUT3, 10–12 OUT4) |
| J3 | J3 IN | per input, three terminals: `INx+`, `INx-`, `GND` (pins 1–3 for IN1, 4–6 IN2, 7–9 IN3, 10–12 IN4) |

J1 has reverse-polarity protection and a 30 V TVS diode; 30 V is the most it
takes.

## Nano pin map

| Pin | Net | Purpose |
| --- | --- | --- |
| D2 | ESTOP_OK | E-stop input, buffered, LOW = stop |
| D3 | INT | bus INT (link JP4) |
| D4 | SYNC | bus SYNC (link JP5) |
| D5 | LED | WS2812B status LED |
| D6 | IN4 | input 4, HIGH = on |
| D7 | IN3 | input 3, HIGH = on |
| D8 | IN2 | input 2, HIGH = on |
| D9 | IN1 | input 1, HIGH = on |
| A0 | OUT1 | output 1, HIGH = on |
| A1 | OUT2 | output 2, HIGH = on |
| A2 | OUT3 | output 3, HIGH = on |
| A3 | OUT4 | output 4, HIGH = on |
| A4 / A5 | I2C_DAT / I2C_CLK | bus I2C (links JP3 / JP2) |

## Status

- Built: not yet built. The silkscreen title reads
  `BREAD Slice / I/O Controller / SLC_IOCT / R2 11-2026`.
- Tested: no bench records yet.
- Known issues: see the [open issues](https://github.com/feastorg/Slice_IOCT/issues).

## Use

Firmware: none yet (`firmware/` holds a placeholder). A sketch must read the
e-stop (D2 on a Nano) with no internal pull-up, as
[Slice firmware](https://github.com/feastorg/bread-infra/blob/main/spec/slice/firmware.md#e-stop-input)
requires of a G3 board.

### Inputs (J3)

- **Floating (isolated):** connect the sensor's output between `INx+` and
  `INx-`. The source must provide its own return path.
- **Board-referenced:** link `INx-` to the `GND` terminal beside it and drive
  `INx+` against board ground.

An input reads OFF below about 7 V and ON from 11 V; it is rated to 30 V. A
reversed input does no harm.

### Outputs (J2)

- **Wet contact:** link `VF` to `OUTx+` (the next terminal) and wire the load
  from `OUTx-` to a `GND` terminal on J3 (pins 3, 6, 9 and 12).
- **Dry contact:** leave `VF` unconnected and use `OUTx+` / `OUTx-` as a DC
  switch, `OUTx+` the more positive, up to 30 V.

Each output is rated 0.7 A and has a unidirectional TVS diode across it (33 V
standoff), which is why the outputs switch DC only. Fit a flyback diode across
an inductive load anyway.

Wet-contact load current returns through J3's `GND` terminals, the board's
ground pour and the NT2 net tie to J1 pin 2. Each J2/J3 position (Phoenix
1990106) is rated 2 A nominal, so one load per `GND` terminal (0.7 A) has
margin, and even the full 2 A VFIELD limit on one terminal stays within the
rating; spread the returns over the four terminals anyway. The `GND` pads join
the pour solidly on both layers, and the narrowest copper on the path is NT2's
2 mm bridge on B.Cu. IPC-2221 asks for about 0.8 mm of 1 oz outer copper for
2 A at a 10 °C rise.

### VFIELD (JP1)

JP1 picks where the `VF` terminals take their supply:

| JP1 shunt | VFIELD |
| --- | --- |
| 1–2 | the external supply on J1 |
| 2–3 | the bus +12 V |

VFIELD is limited to 2 A in total. Taking it from the bus loads the backplane's
12 V supply.

### E-stop

Bus E_STOP (J4 pin 6) reaches a 100k pull-down (R17) through R14 (1k), so an
open, low or unplugged line is a stop. U10 (SN74LVC1G17) buffers it to
ESTOP_OK, which drives Q2: Q2 closes the common return of all four output
relay LEDs, so a stop, or a Slice pulled from the bus, turns every output off
whatever the Nano does. The Nano reads ESTOP_OK on D2 through R16 (1k). JP6
(BENCH, a solder jumper, open by default and marked OPEN IN LOAF) pulls the
line high through R18 (10k) for use off the Loaf; leave it open in a Loaf.

### Bus links (JP2–JP5)

JP2–JP5 are solder links, bridged by default, between the bus lines (I2C_CLK,
I2C_DAT, INT, SYNC) and the Nano. Cut one to isolate that line from the Nano.

More in the [documentation](https://feastorg.github.io/hardware/Slice_IOCT/),
including the
[r2 revision plan](https://feastorg.github.io/hardware/Slice_IOCT/revision-r2/).

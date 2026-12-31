# Startup and calibration

From an assembled machine to the first dry run. **Follow the order.** Every step finds faults that would be dangerous or expensive in the next one. The commands work in the simulation today. Nobody has tried them on a real machine.

Before you start: the [assembly checks](04-assembly.md) are done, and an electrician has checked the cabinet.

## 1. Cabinet without motors and welder

Motor plugs out, welder unplugged, key in DRY.

1. Measure every supply before you plug in the boards: 24 V, 36 V, 5 V, polarity.
2. Load the firmware: hold the button on the Pico, plug in USB, copy `weld_supervisor.uf2` onto it. [How to build it](../../firmware/weld_supervisor/PROTOCOL.md#2-build-test-flash).
3. Press each E-stop and open the door. KM1, KM2 and KM3 must drop out every time and stay out until you press reset.
4. Pull one wire of each E-stop channel in turn. The relay must refuse to start.
5. Set the drives' switches: 3.8 A peak, half current at standstill, 3200 steps per turn. Set the motion card's encoder jumpers to differential.

## 2. Motors

1. **Measure the screw lead.** Motor power off: turn each screw ten turns by hand and measure the travel. Enter `screw_lead_mm`.
2. Measure the travel of each axis between its collars. Enter `axes`.
3. Mark both as `confirmed` in the [machine file](../../machine/arc_one.yaml), with date and name. Also `stops`, once the collars are set. Only then `openweld config --hardware --out DIR` writes the motion configuration.
4. **One axis at a time, slowly, hand on the E-stop.** Check the direction and that 100 mm on the screen are 100 mm on a ruler.
5. Home. Then tune: raise P until the following error stays below 0.1 mm at full speed.

## 3. Brake

```bash
openweld calibrate brake programs/v_groove_100mm.yaml --supervisor /dev/ttyACM0
```

The motor pulls against the closed brake. The brake must win. The machine then stops with a following error, which is the good result. Switch it on again.

## 4. Scanner

First [connect it and look at a plate](05-scanner.md). Then find out where it really sits:

1. Unscrew the contact tip and fit the **calibration pin**: a straight steel pin, 2 mm thick at its end, exactly as long as contact tip plus 15 mm.
2. Clamp a test plate with a clean, machined V-groove.
3. Run, and run again to confirm:

```bash
openweld calibrate scanner programs/v_groove_100mm.yaml --supervisor /dev/ttyACM0 --write --operator "Your name"
```

The scanner measures the groove and the end of the plate. Then the pin touches the same places. The difference is the mounting error: along the weld, sideways, in height, and the delay of the scanner's clock. **This is the only step that finds a scanner mounted off to the side.** Without it, every weld is beside the joint by that amount and nothing else notices.

Repeat it whenever the scanner or torch holder was touched, and after every collision that bent something.

| Simulated test | True | Measured |
|---|---|---|
| Sideways | 0.70 mm | 0.70 mm |
| Height | −1.10 mm | −1.10 mm |
| Along the weld | 61.5 mm | 61.5 mm |
| Clock delay | 30 ms | 32 ms |

## 5. Torch coupling and homing

```bash
openweld calibrate torch programs/v_groove_100mm.yaml --supervisor /dev/ttyACM0 --write --operator "Your name"
openweld calibrate home  programs/v_groove_100mm.yaml --supervisor /dev/ttyACM0 --write --operator "Your name"
```

Still with the pin. The first asks you to trip the coupling by hand five times, the second homes five times. The pin must come back within 0.15 mm.

## 6. Current sensor

Compare the current on the screen with a clamp meter while a welder welds a scrap plate by hand on this machine's cable. Correct `sensor_a` in proportion. With no current the screen must show less than 3 A.

## 7. Acceptance test

Now run the [acceptance test](27-acceptance.md).

## Every day

- Look at torch, cables, chains and window.
- Press each E-stop once.
- `openweld calibrate brake ...`

## When you must measure again

| After | Repeat |
|---|---|
| New contact tip | Cut the wire to length, dry run |
| Collision | Look at the torch, then `calibrate torch` and `calibrate scanner` |
| Scanner, torch holder or Z column moved | `calibrate scanner` |
| Motor, coupling or screw changed | Steps 2 and 5 |
| Relay, contactor or safety wiring changed | Step 1, and the safety validation |

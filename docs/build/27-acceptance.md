# Acceptance test

Thirteen steps that prove the machine does what this project says. The same script runs on the simulated and on the real machine. It says what to do by hand, watches the inputs until it has happened, and writes a report with every measured value.

```bash
openweld accept programs/v_groove_100mm.yaml --simulate --speed 0 --weld --operator "Your name"
openweld accept programs/v_groove_100mm.yaml --supervisor /dev/ttyACM0 --operator "Your name"
```

The second command does everything except the weld. Add `--weld` only after the independent safety validation, with a qualified welder.

| Step | What | Limit |
|---|---|---|
| A1 | Every switch reaches the supervisor | Seen in both positions |
| A2 | No restart without reset and switching on | |
| A3 | Axes go where they are told | 0.05 mm, both Y motors within 0.1 mm |
| A4 | E-stop while moving | Still within 0.5 s and 5 mm. Head sinks less than 1 mm |
| A5 | Z brake holds against the motor | |
| A6 | Dry run of the job | No fault, scanner and touch agree within 0.8 mm |
| A7 | Tracking follows a plate moved by 1 mm | Within 0.15 mm |
| A8 | Torch collision stops the dry run | Less than 3 mm |
| A9 | Frozen program stops the motion | Less than 3 mm |
| A10 | Trigger drops when the program goes silent | Within 0.35 s |
| A11 | Trigger drops when no arc starts | After 1.0 s |
| A12 | Trigger is refused without gas | |
| A13 | Test weld | Root within 0.5 mm of the joint, ISO 5817 level C |

A10 to A12 switch the real trigger relay. **The welder must be unplugged for them.** The program asks.

A7 needs a hand on the real machine: loosen the clamps after the scan and push the plate against a 1 mm feeler gauge. The script marks it as not done.

## Results so far

All 13 steps pass on the fast simulation and on LinuxCNC with simulated motors. Two mistakes were found that way: homing a second time was refused, and the simulation had not cut the motor power on an E-stop. The test also fails when it should: with a slipping brake, a displaced scanner, or a supervisor that is kept alive by something else.

**This is a function test, not a safety validation.** It checks each stop once, with everything else working.

## Test welds

For A13 and for every new job, weld at least three test pieces:

1. Look at the surface against ISO 5817 level C: cracks, pores, undercut, overlap, spatter.
2. Cut one piece across, polish and etch it. Measure how far the root sits beside the joint, and look for lack of fusion at the walls.
3. Bend two strips, root and cap outside.

The weld records give current, voltage and heat input for each pass. They belong with the test pieces.

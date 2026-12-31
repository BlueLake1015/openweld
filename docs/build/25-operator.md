# Running the machine

The operator screen, and the same thing from the keyboard. **It has only run with the simulated machine and with LinuxCNC on simulated motors.**

![Operator screen during a simulated weld](screen/welding.png)

## Try it

```bash
openweld screen --simulate                   # then open http://127.0.0.1:8080
openweld run programs/v_groove_100mm.yaml --simulate --speed 0 --yes
```

The simulated machine has extra buttons for its switches: E-stop, door, key, gas, air and torch. Press them during a weld and see what happens. `--speed 5` runs five times faster.

## A working day

1. Switch on, press reset at the cabinet, then **Switch on** and **Home the axes** on the screen.
2. Do the [brake test](26-startup.md#every-day): `openweld calibrate brake`.
3. Choose the job. Key in DRY. **Start dry run** and answer the questions.
4. Key in LIVE. Open *Weld with a real arc*, enter your name, confirm that you are qualified, **Start welding**.
5. Between the passes the program tells you the next welder settings and waits. A welder with 0 to 10 V inputs is set automatically.
6. The door stays locked for 3.5 minutes after the last arc, until the fume is gone.

## What the program insists on

- **A clean dry run first.** Same job file, same machine file, at most 12 hours old. After a collision it has to be repeated, because the torch may have moved.
- **A name** for every weld.
- **Hands and eyes.** It asks about clamps, wire length, gas and people in the cell. It cannot check your answers.

*Stop job* turns the arc off, stops and lifts the torch. **It is not an emergency stop.** In danger use the red button.

## When something stops

The screen says what happened and what to do, for all 28 kinds of fault. The words are in [help.py](../../openweld/help.py). After a stopped weld, grind the end before you go on.

## Records

Every job leaves a file in `records/`: job and machine settings, operator, every event, and for each pass the travel, speed, current, voltage, heat input and the largest seam correction. Stopped jobs too. Keep this folder in your backup.

## Security

The page is only reachable from the control PC itself, and other web pages cannot press its buttons. Do not put it on the network: there is no login.

## How it fits together

| File | Role |
|---|---|
| [station.py](../../openweld/station.py) | One way to reach the simulated and the real machine |
| [runner.py](../../openweld/runner.py) | Runs one job at a time and writes the records |
| [screen.py](../../openweld/screen.py), [screen.html](../../openweld/screen.html) | The page. No internet and no extra software needed |

On the real machine start LinuxCNC first, then `openweld screen --supervisor /dev/ttyACM0`. It refuses until everything in the machine file has been [measured](26-startup.md).

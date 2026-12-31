# Laser scanner

The driver for the Micro-Epsilon scanCONTROL LLT30x0-25. It feeds the live tracking described in [gantry welding](01-gantry-welding.md). **It has never seen a real scanner, and never run with the maker's library.** All tests use a stand-in library written from the maker's documentation.

## Try it

```bash
openweld scanner check --fake --job programs/v_groove_100mm.yaml     # simulated scanner
openweld scanner record test.scan --fake --seconds 10                # also store the raw frames
openweld scanner replay test.scan --job programs/v_groove_100mm.yaml # judge a recording
```

`check` reports lost frames, delays, missing points and points at full brightness. With `--job` it also looks for the groove. Without `--fake` it connects to the real scanner **and switches the laser line on**. The laser goes off again at the end. If the program crashes or the cable is pulled, the scanner may keep its laser on.

## How it fits together

| File | Role |
|---|---|
| [scancontrol.py](../../openweld/io/scancontrol.py) | The driver: settings, connection, decoding, timing, recordings |
| [scanner_cli.py](../../openweld/scanner_cli.py) | The commands above |
| [fake_mescan.c](../../integrations/scancontrol/fake_mescan.c) | Stand-in for the maker's library `libmescan`. Same functions, same bytes, with a drifting clock, delays and lost frames |
| [test_scancontrol.py](../../tests/test_scancontrol.py) | Tests, including a complete simulated weld through the driver |

At every start the driver writes all the settings it depends on and reads them back, so old settings stored in the scanner do not matter. It uses 25 frames per second, 0.5 ms exposure and 512 points across the line, about 0.05 mm apart.

**Glare.** Points that are too wide, too dim, or wide at full brightness are dropped. The limits are guesses. Set them from recordings on real steel.

**Time.** Every frame carries the scanner's own clock, which starts again every 128 seconds. The driver compares it with the arrival times and uses the fastest frames, because the network can only add delay. The shortest delay itself cannot be measured this way. It belongs in `clock_offset_s` in the machine file.

**Failures.** A lost connection stops the job at once. If frames stop, or arrive damaged, tracking stops the weld after 0.5 s.

## What was checked

| With the stand-in | Result |
|---|---|
| Time error after removing the constant delay, clocks 200 ppm apart, two restarts of the scanner clock, up to several ms of random delay, 3 % lost frames | 0.6 ms RMS, 1.7 ms at most |
| Complete weld, plate moving 0.6 mm after the scan, 2 % lost frames | Root 0.15 mm sideways RMS, the same as without the driver |
| A 30 ms delay that nobody entered in `clock_offset_s` | Up to 0.1 mm extra height error, near the start |
| Scanner stops, groove hidden, cable pulled | Weld stops each time |

The byte format, clock format and settings come from the maker's documentation (linLLT 1.0.0). They were not compared with the maker's own decoding.

## Installing the maker's library

You need it on the control PC only.

1. Install the camera library it builds on: `sudo apt install libaravis-dev meson ninja-build`.
2. Get the *scanCONTROL Linux SDK* from the [maker's download page](https://www.micro-epsilon.com/2d-3d-measurement/laser-profile-scanners/software/download/). They ask for contact details. The library is open source (LGPL-3.0).
3. In its `libmescan` folder: `meson setup build && ninja -C build && sudo ninja -C build install && sudo ldconfig`.
4. If it lies somewhere else, set `OPENWELD_LIBMESCAN` to the file.

## First steps with the real scanner

Read the scanner's laser safety instructions first. No reflective parts, no welding.

1. Connect it to its own gigabit network port, not to the one for the motor card.
2. Put a flat plate 85 mm below the scanner window and run `openweld scanner check`. An "unknown model" error means the library does not know this version. Ask the maker for a newer one.
3. **Directions.** Raise the plate: z must grow. Move the torch to +Y: the groove must move to smaller y. If not, set `mirror_y`.
4. **Exposure.** Run `check --job` over a real groove. Shorten the exposure until almost no points are at full brightness, but the groove is found in every frame.
5. **Record** clean, ground, rusty and tacked plates. Set the glare limits from these files.
6. **Measure the position and the delay** of the scanner and enter them in the machine file. Nothing in this driver can find a scanner that is mounted sideways by 0.5 mm.
7. Only then record next to a burning arc, with another machine or a person welding. This decides whether the filter and the distance of 60 mm are good enough.

## Known limits

- Only the 25 mm models of the 30xx series.
- Exposure is fixed. The scanner's automatic exposure is available but off, because arc light would steer it.
- The scanner is started once. After a lost connection, start the program again.

# OW-LAT330 A · Passive recorder study

> Some files mentioned here were removed when the project was focused on the gantry. They are in the Git tag `archive-2026-12-30`.

[Editable schematic](OW-LAT330.kicad_sch) · [Layout](OW-LAT330.kicad_pcb) · [Schematic PDF](OW-LAT330.pdf) · [Layers](layers.pdf) · [Signal identities](pins.csv) · [Parts](parts.csv)

**Unbuilt alternative.** This project is separate from the [OW-LAT A baseline](../../cell/OW-LAT/). It is intended only for the existing simulated and detached 3.3 V instrument study. No field connection or machine function is provided. Do not send the review plots to production.

- The 16 series positions use a 330 Ω candidate. The [Yageo RC0805FR-07330RL specification](https://www.yageogroup.com/component-documentation/download/specsheet/RC0805FR-07330RL) identifies a 1% 0805 resistor. Check pulse stress, driver current, rise time and protection independently. The SPICE sweep assumes an ideal source, 33 Ω upstream and a lumped load.
- Header nets and pin numbers are unchanged. Plated header drills increase from 1.0 to 1.1 mm, with 1.9 mm pads. Check the actual finished holes and mating tails, socket height, stack and insertion clearance. The header comparison includes both versions. Substitute this design only in alternative calculations.
- The [ERC](erc.rpt) and [DRC](drc.rpt) reports list the ignored checks. Neither the empty violation lists nor matching review drills establish signal integrity, EMC or manufacturing capability. No board, device or installation was tested.

From the repository root with KiCad 10 run `python -m hardware.arc_one.cell.lat330` to regenerate the project, schematic, plots and reports. The generator overwrites its own outputs. Use a disposable checkout to preserve manual changes. Run `python -m tools.electronics_trial --out build/electronics` to compare both sets of net names and drill positions.

# Batch 37 · Input carrier and cabinet tradeoffs

[Alternative board](../../hardware/arc_one/variants/OW-LAT330/) · [KiCad schematic](../../hardware/arc_one/variants/OW-LAT330/OW-LAT330.kicad_sch) · [Layout](../../hardware/arc_one/variants/OW-LAT330/OW-LAT330.kicad_pcb) · [Circuit results](../results/electronics/spice330.csv) · [Enclosure results](../results/electronics/budget.csv)

**Unbuilt instrument study.** The original seven boards and purchasing baseline are unchanged. OW-LAT330 A is a mutually exclusive alternative for the detached input-only recorder. It carries no field power, actuator, welding enable or safety function.

## Signal timing

The [revised carrier](../../hardware/arc_one/variants/OW-LAT330/README.md) keeps the Pico and input headers and all 16 channel assignments. The resistors move toward the input headers. The alternative uses 330 Ω instead of 1 kΩ. Inspect the [schematic](../../hardware/arc_one/variants/OW-LAT330/OW-LAT330.pdf), [copper](../../hardware/arc_one/variants/OW-LAT330/layers.pdf) and [pin table](../../hardware/arc_one/variants/OW-LAT330/pins.csv) together.

The [lumped RC calculation](../results/electronics/response.csv) and ngspice 42 use a 3.3 V ideal source with 33 Ω upstream resistance. The assumed rising threshold is 70% of full scale. At 200 pF the simulated crossing changes from 248.74 to 87.41 ns. With 50 ns skew that leaves 62.59 ns of the 200 ns sample interval. The alternative reduces cases exceeding one interval from eight to four of 15, with the original skew and capacitance cases. At 500 pF the new delay alone exceeds 200 ns. The initial ideal step current increases from 3.19 to 9.09 mA. Real driver impedance, pulse limits, signal reflections, receiver thresholds, cable return, fault currents, EMI and actual edge alignment must be resolved. These calculations do not select a production resistor.

## Footprint and drill review

The [assembly comparison](../results/electronics/assembly.csv) covers 65 header positions across the original designs and the alternative. The checker compares plated and nonplated hole coordinates and diameters with each review archive. For a hypothetical square tail up to 0.66 mm on each side and a 0.08 mm reduction in drill diameter, the baseline 1.0 mm drill has −0.0134 mm diametral margin. The alternative 1.1 mm drill gives +0.0866 mm with a nominal 0.4 mm annular ring. These assumptions require supplier confirmation. Confirm finished bore, plating, tolerances, material stack, tail straightness and assembly process with the manufacturer.

An initial KiCad check identified overlapping resistor references near GRAY3 and GRAY4. Moving the references and re-spacing the schematic removed the overlaps. KiCad 10.0.9 reported zero configured ERC and DRC violations, zero unrouted items and zero schematic parity findings for the revised carrier. The reports list excluded checks.

## Cabinet alternatives

The new study repeats 72 [original cases](31-production.md) for each design. The comparison assumes the IPC and adapter are moved outside the thermal enclosure. It retains the IPC's electrical demand, models capacities of 150, 20 and 250 W on the three independent supplies and adds an 8 W cooling load. The model assumes 8 W/K of extra heat transfer. The cooling-loss case removes that extra thermal path while retaining electrical demand. No power supply, fan, protective device or enclosure is selected by this analysis.

| Scenario | Negative rail margins | Largest cycle peak |
|---|---:|---:|
| Original | 32 / 72 | 104.7 °C |
| Separate IPC with added cooling | 0 / 72 | 47.4 °C |
| Separate IPC with cooling loss | 0 / 72 | 64.5 °C |

The stress cases include auxiliary load uncertainty up to 50% and derating down to 60%. The revised thermal boundary omits the relocated equipment's own environment. The 250 W scenario is an upstream capacity assumption and does not qualify the existing adapter. The next review requires actual peak demand, installed geometry and ventilation, device derating, and a site-specific power and protection design.

```bash
python -m tools.electronics_trial --out build/electronics
python -m tools.edge_spice --alternate --out build/electronics
```

The optional board generator is described in the [variant notes](../../hardware/arc_one/variants/OW-LAT330/README.md). Use a separate checkout when regenerating KiCad and plot files.

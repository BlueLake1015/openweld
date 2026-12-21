# Arc One electrical design review

**Status · Engineering references and simulation only. No fabrication or live commissioning release.**

Start with the [input board schematic](review/taktflow-io-breakout.pdf), [camera schematic](review/ov9281-dual-camera-board.pdf) and [cabinet drawings](upstream/cabinet/linuxcnc_deckel_fp4nc/wiring%20diagrams/_FP4NC%20LinuxCNC%20Retrofit%20Circuit%20Diagrams%20250616.pdf#page=7). The [hardware directory above](../README.md) contains the original Duet 6HC motion board. None of the additions changes a machine command, enables a laser or controls a welder.

I selected nine projects with inspectable sources. The [manifest](sources.json) records the exact commits, selected paths, licences and hashes of 222 files. The sources are local copies. The licences in their respective directories also govern the corresponding CAD exports in [review](review/). Treat these as separate projects when planning a product. In particular, keep the GPL sources separate from OpenWeld's Python package and review redistribution obligations. The OpenWeld review text and mapping are CC BY-SA 4.0.

## What to open

| Function | Local files | Source and terms | Decision |
|---|---|---|---|
| 24 V feedback | [TaktFlow KiCad, schematic, BOM, Gerbers, example](upstream/io/taktflow-io-breakout/) | [Skillerpwns](https://github.com/Skillerpwns/taktflow-io-breakout/tree/a90f2dd838e0676e5bfe0fdca24005d3c2369104) · CERN-OHL-P 2.0, example public domain, branding excluded | First choice for the seven WIS monitor inputs. Upstream calls revision A unbuilt. |
| Isolated outputs and hardware inhibit | [Slice IOCT KiCad](upstream/io/Slice_IOCT/hardware/) · [PDF](review/BREAD_Slice.pdf) | [FEAST](https://github.com/feastorg/Slice_IOCT/tree/9dc8450d60003296e756d11e28b2b9cec65bb051) · GPLv3 | Useful circuit for a low-voltage dummy load. Arduino Nano platform, unbuilt, firmware is a placeholder. |
| Alternate cabinet I/O | [Mesa breakout KiCad, DIN mount, STEP and BOM](upstream/io/Mesa-7i96s-P1-Port-BOB/) · [PDF](review/db25-bob-io.pdf) | [Szymon423](https://github.com/Szymon423/Mesa-7i96s-P1-Port-BOB/tree/2ec51db043217e6ba1aff3e4f36a2393287d0dab) · CC BY 4.0 | Twelve isolated inputs and five solid-state outputs. Useful layout and mounting reference. The Mesa P1 interface differs from Duet and Pico. |
| TIG sequencing and isolated switching | [Two KiCad boards](upstream/weld/tig-welder/boards/) · [Pico firmware](upstream/weld/tig-welder/firmware/pico/) · [controller PDF](review/pico-controller.pdf) · [outputs PDF](review/slow-switching-outputs.pdf) | [Christophe Clienti](https://github.com/cclienti/tig-welder/tree/68451a8f2615731c495c34dc78c010957dbd0cf8) · GPLv3 | Study only. Controller for a different TIG power stage. Both boards have layout errors. Do not substitute its firmware for WIS. |
| Monochrome global-shutter imaging | [OV9281 dual-camera KiCad](upstream/optics/ov9281-camera-board/) · [PDF](review/ov9281-dual-camera-board.pdf) | [Antmicro](https://github.com/antmicro/ov9281-camera-board/tree/ea69666fa06f66a0691e50eebff9356cc2a08e32) · Apache 2.0 | Single-view image format supported in the simulator. The board needs a compatible CSI-2 host and driver. |
| Laser module switching | [ZUM Scan shield](upstream/optics/zum/zum-scan/) · [Core 2.6](upstream/optics/zum/zum-core/) | [BQ](https://github.com/bq/zum/tree/f27d5a2f2a652cb281b16d19b4cfb648e63b3ec1) · CC BY-SA 4.0 | Altium designs and BOMs. [Shield schematic](upstream/optics/zum/zum-scan/bqZUM_Scan_Shield_Rev.4.PDF) shows BS170 switches for modules. A suitable emitter, regulated driver, enclosure and protective interlocks remain open. |
| Scanner firmware | [Horus AVR source](upstream/optics/horus-fw/) | [BQ Labs](https://github.com/bqlabs/horus-fw/tree/a15546925095df8ba11dadf438a622b732c72dc4) · GPLv3 or later | Ciclop turntable firmware. ATmega328P build completed with warnings. No synchronization with the camera or gantry. |
| Optical calibration | [Horus algorithms and calibration](upstream/optics/horus/src/horus/engine/) | [LibreScanner / Mundo Reader](https://github.com/LibreScanner/horus/tree/420612d5bd64dcff08f8859e14c7b25bcc226c58) · GPLv2 | Selected legacy source for stripe segmentation, calibration and triangulation. The simulator uses an independent implementation. |
| Cabinet and protective functions | [24-page wiring set](upstream/cabinet/linuxcnc_deckel_fp4nc/wiring%20diagrams/) | [Dave Walters](https://github.com/davewalters/linuxcnc_deckel_fp4nc/tree/d4f9996455638410502dc273298032db2e55df5d) · MIT, see [author's safety notice](upstream/cabinet/linuxcnc_deckel_fp4nc/README.md) | Real Deckel FP4NC mill retrofit. PDF reference only. Pages 3–6 cover distribution, 7 covers the safety relay, gate, E-stops and brakes, 8–9 cover I/O and 23–24 show terminal strips. |

## Integration decisions

### WIS feedback

[feedback.csv](feedback.csv) maps two instances of TaktFlow to the existing [WIS signals](../../../electrical/netlist.csv). It is a proposed replacement for the seven optocoupler input cells. Board A covers safety relay status, key, door and gas. Board B covers extraction and the two relay feedback contacts. Its fourth channel stays unused. The firmware treats extraction as diagnostic. No monitoring input performs the protective function.

The exported [nets](review/taktflow-io-breakout.nets.csv) show J4 field inputs through R23–R26 to U8, with a shared input common. The four MCU outputs go to J8 with 10 kΩ pull-ups to 3.3 V. The checker verifies this topology and the active-low GPIO mapping. Physical polarity, thresholds, power loss, isolation, EMC and wiring faults still need testing on a de-energized machine using a separate low-voltage test fixture. Do not substitute the AC clamp channels for the DC Hall measurement. Touch sensing, the Hall front end and force-guided relay feedback still require their own hardware review.

### Welder interface and output inhibit

**Do not connect the imported boards directly to the welder or use them as a safety relay.** The source for the Arc One configuration reserves io1.out for welding. That pin assignment establishes neither remote-port ratings nor authorization to strike an arc. This integration leaves it unused.

- The [TIG output nets](review/slow-switching-outputs.nets.csv) show J2 and J3 reaching PC817 LEDs without onboard series resistors. R2 pulls the Q2 base toward +12 V when U2 stops sinking current. Loss of input can therefore energize the relay driver. Both relay coils share the same driver. They cannot independently implement WIS trigger and touch commands. The upstream controller also uses GP8 and GP9 as outputs where WIS expects inputs. No output mapping is approved.
- [Slice IOCT](review/BREAD_Slice.nets.csv) routes the bus inhibit through U10 to Q2, which controls the common return of four photo-MOS drive circuits. This provides a concrete output-inhibit example. The shared gate, bench override, DC-only outputs and absence of independent contact feedback rule it out as the cell safety system.
- The [Mesa netlist](review/db25-bob-io.nets.csv) powers U11 and U18 from 5 V and connects their outputs to J7. Do not assume compatibility with Pico logic. Neither that alternate board nor Slice is required for the proposed TaktFlow inputs.
- The actual welder model, OEM automation connector drawing, isolation requirements, remote trigger mode, idle/fault behavior and arc-established feedback are unknown. These determine the interface design. A purpose-designed output stage, independent hardware permission, mutually exclusive trigger and touch paths, measured stop behavior and fault testing remain necessary.

### Cabinet and safeguarding

Keep the Deckel wiring as a study example. Page 7 includes machine-specific override paths. Do not transfer those paths, component ratings or terminal numbers into a welding cabinet. No complete Arc One cabinet drawing, terminal schedule, wire sizing, protective-device coordination or validated safety circuit is provided. The [earlier PAROL6 design](../../../electrical/README.md) belongs to a different machine.

The cell integrator needs to assess the actual machinery and jurisdiction, define the required safe states for motion including gravity on Z, arc power, laser emission and fume extraction, and validate stop, restart prevention and guard behavior independently of application software. The [OSHA robotics guidance](https://www.osha.gov/otm/section-4-safety-hazards/chapter-4), [laser hazard guidance](https://www.osha.gov/laser-hazards/hazards) and [ISO 10218-2 scope](https://www.iso.org/standard/73934.html) provide background. Applicability to this Cartesian machine needs assessment. The [Pilz PNOZ s4.1 manual](https://www.pilz.com/download/open/PNOZ_s4_1_Operat_Man_21890-EN-07.pdf#page=15) is a manufacturer example of monitored start and feedback. No safety device was selected or certified here.

### Tracking head

The camera uses a 50-pin interface. [J3 signals](review/ov9281-dual-camera-board.nets.csv) include two VSYNC nets. The sensor STROBE pins are unconnected and R6 links the two sensor-side sync nets in the schematic. Verify assembly options and synchronization on hardware. The ZUM stack does not capture CSI-2 data. The [recorded-image guide](../../../docs/build/08-electrical-and-imaging.md) explains the software handoff. Mounting, working distance, optics, spectral filtering, shielding against spatter, timestamp registration and calibration under arc light remain open.

## Verification

Run the following from the OpenWeld root. The first check uses only Python's standard library. The second additionally requires KiCad CLI 10.0.9 and Python package `sexpdata`.

```bash
python tools/check_electrical.py
python tools/check_electrical.py --cad
```

[Review files](review/) contain exported schematics, pin/net tables, build logs and KiCad reports. The checks compare sets of component pins on each multi-pin net without relying on auto-generated names. All 337 sets matched. Single-pin nets, physical continuity, component ratings, creepage, assembly options, library accuracy and safety performance remain unverified.

| KiCad project | Multi-pin nets | DRC errors | Warnings including parity |
|---|---:|---:|---:|
| [TaktFlow](review/taktflow-io-breakout.rpt) | 26 | 0 | 38 |
| [Slice IOCT](review/BREAD_Slice.rpt) | 63 | 0 | 77 |
| [Mesa breakout](review/db25-bob-io.rpt) | 101 | 0 | 146 |
| [OV9281](review/ov9281-dual-camera-board.rpt) | 56 | 0 | 94 |
| [TIG Pico](review/pico-controller.rpt) | 75 | 77 | 313 |
| [TIG switching](review/slow-switching-outputs.rpt) | 16 | 4 | 90 |

I used `kicad-cli pcb drc --schematic-parity` on the original layouts with their saved zones. The temporary KiCad installation lacked the global footprint libraries and reported a missing API schema at startup. The CLI completed all six checks and netlist exports. Missing library comparisons account for many warnings. Others include silkscreen, generated net names and footprint field differences. The TIG controller shows 73 clearance errors and four thermal relief errors. The switching board has four clearance errors. Re-run checks with the complete project libraries and a proposed fabricator's rules before any fabrication decision. The two ZUM Altium boards received a file and schematic review only.

- [TIG build log](review/tig-build.log) includes the first unsuccessful build and successful retry using GNU Arm 10.3.1, [Pico SDK 1.1.2](https://github.com/raspberrypi/pico-sdk/tree/afc10f3599c27147a6f34781b7102d86f58aa5f6) and [TinyUSB](https://github.com/raspberrypi/tinyusb/tree/11c23f88bf42f64ce14b8a7b0b2a4e207dc4dd12). The SDK's host pioasm tool needed `-include cstdint` with GCC 13.3. The application sources are unchanged. SDK, TinyUSB, power-stage boards and third-party datasheets are outside this selection.
- [Horus build log](review/horus-build.log) records `make all` with avr-gcc 7.3.0. Warnings include implicit function declarations. The files `ldr.h` and `laser_control.h` reuse an include guard. Review those issues before porting. No firmware was flashed or supplied as a deployment binary.

## Other projects checked

[EmbeddedPioneer plasma CNC](https://github.com/EmbeddedPioneer/Track-Based-Industrial-CNC-Plasma-Cutting-Machine) identifies missing PCB originals. [Scion's interlock](https://github.com/ScionResearch/interlock-safety-relay) lacked a clear reuse licence in the inspected tree. [PiPLC](https://github.com/Chrismettal/PiPLC/tree/568b9326d6180237696733a683f49550909fe949) showed unconnected items and shorts in a local KiCad 9 check. [Tinkerforge's dual relay](https://github.com/Tinkerforge/industrial-dual-relay-bricklet) needs its own module stack and does not provide the WIS relay feedback arrangement. These were excluded.

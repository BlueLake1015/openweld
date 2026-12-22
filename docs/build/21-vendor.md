# Batch 15 · Vendor and site review

The [OWLAT3 follow-up](22-encoder.md) revisits the 100 kHz recorder limitation below using a separate 5 MHz simulation and firmware target. Physical verification is still pending.

**Engineering hold.** The [three review sheets](../results/vendor/interfaces.pdf) summarize scanner alignment, the drive pattern and an encoder timing failure. The [candidate register](../results/vendor/selection.csv) retains nine pending selections. No field configuration, purchasing decision, safety approval or fabrication authorization follows from these checks.

## 65 · Manufacturer geometry

The [local generator](../../cad/arc_one/vendor_fit.py) checks SHA-256 for each downloaded archive and selected STEP member before import. Public Git history contains the comparison results and the original OpenWeld D70 gauge. Vendor CAD and assemblies containing it stay in the ignored build directory. Check supplier terms before forwarding those files.

- [Micro-Epsilon CAD catalogue](https://www.micro-epsilon.com/service/download/cad-files/) provides the [30x0/30x2 family STEP archive](https://www.micro-epsilon.com/fileadmin/download/cad/scanCONTROL-LLT-30xx--STEP.zip) and [protective housings](https://www.micro-epsilon.com/fileadmin/download/cad/scanCONTROL-LLT-Housing-30xx--STEP.zip). The MB25 model is a family reference. Confirmation of the exact LLT3000-25/BL revision is pending.
- The [fit record](../../cad/arc_one/vendor/fit.json) places MB25 at (103.5, 96, 0) mm relative to the nominal tip. The three body axes coincide with the T32 pattern. Nine physical solids replace the previous sensor proxy. The remaining thin measurement field markers and annotations are excluded from the mechanical assembly. The field markers intersect S04. No other positive intersection above the analysis threshold was found between the tested markers or physical sensor and the remaining T30 parts. This does not account for refraction, focus, cable exits or the optical effect of the pane. The two housing files imported as faces with no closed solids, so neither replaces S07.
- The [scanner manual](https://www.micro-epsilon.com/fileadmin/download/manuals/man--scanCONTROL-30xx--en.pdf) gives a nominal 77.5–92.5 mm range and an 85 mm midpoint for this family. See pages 36 and 43 for the mounting references. In the [flat stock comparison](../results/vendor/optics.csv), X and range were inside the nominal window at all 950 saved exposures. At clearance Z 128 the calculated distance is 116 mm, outside the nominal range. These calculations use the CAD plate at Z 97, a fixed orientation and the sensor datum 85 mm above the tip. They do not measure a groove.
- The [Fronius CAD portal](https://cad-download.fronius.com/) requires sign-in. Obtain the actual torch, coupling, insulated mounting, connector envelopes and tool datum by order number. The [iWave Robotics instructions](https://manuals.fronius.com/html/4204260434/en-US.html) exclude pneumatic clamping unit 44,0350,8686 on the straight 0° TIG Torch Body 450i W R. The PAP assembly and T31 retention geometry remain unresolved. The local head model still uses a provisional torch.

With the [review environment](18-digital.md#local-installation) active, run the following from the repository root. Download needs curl. The second command reuses the verified archives without network access. The output assemblies are separate head and cabinet studies, not a rebuilt full gantry.

```bash
python -m cad.arc_one.vendor_fit --fetch
python -m cad.arc_one.vendor_fit
```

Files appear at `build/vendor/V70-head.step` and `build/vendor/V70-cabinet.step` with 29 and 114 solids respectively. The cache filenames for manually obtained archives are `scanner.zip`, `housing.zip` and `drive.zip`. A changed hash requires rechecking the file selection, solid ordering and datums.

## 66 · Scanner SDK

The [Linux SDK request page](https://www.micro-epsilon.com/2d-3d-measurement/laser-profile-scanners/software/download/?pt-preselect=2554) lists version 1.0.1 and delivers a link by email. The pinned [SAM XL driver](../../third_party/scancontrol/README.md) describes 1.0.0. No request or account registration was made.

The [probe](../../integrations/scancontrol/sdk_probe.cpp) compiles and links in a temporary directory using the local trusted pkg-config environment. It never runs the executable. The [local result](../results/vendor/sdk.json) linked Aravis 0.8.30 and GLib 2.80.0. Missing llt and mescan prevented testing the conversion API. A successful link would still require a real ROS driver build, known profiles, measured timestamps and [independent exposure registration](19-moving.md). The earlier simulated callback fixture does not establish vendor compatibility.

## 67 · PROFINET identity

The [RI FB PRO/i manual](https://www.fronius.com/~/downloads/Perfect%20Welding/Operating%20Instructions/42%2C0410%2C2200.pdf) revision 026-19102026 page 62 gives vendor 0x01B0 and device 0x0320. The copper and fibre options have different order numbers. Even a matching device ID is insufficient to identify the installed configuration. A [historical PI certificate](https://uk.profibus.com/index.php?eID=dumpFile&f=68602&t=f&token=c2167d9cf23357238e6bd83659daafce79fe384e) describes a particular firmware, access point and file. It cannot replace the ordered device description.

The [offline reader](../../tools/vendor_inputs.py) checks the XML identity and lists access points and individual I/O blocks. It reports simple numeric and octet-string widths only. A 40-byte pair in one block is an observation. Mixed modules, slot selection, firmware, process image, word order and licensing still require OEM and controller-project review. This tool cannot validate a GSDML schema, configure a bus or prove the standard image. Tests use synthetic XML. No matching supplier XML was obtained.

## 68 · Motion component selection

The [EM542S product page](https://www.leadshine.com/product-detail/EM542S.html) provides a [V3.0 STEP](https://www.leadshine.com/upfiles/downloads/ac375dbb388f803e4552e5cd526aa8f8_1650880147162.zip) and [manual](https://www.leadshine.com/upfiles/downloads/38ca2ca53b17e368fe8406e9d8b1b426_1650880166787.pdf). Four side-mounted drive bodies fit the reserved bays. The [D70 gauge](../../cad/arc_one/vendor/D70.step), [DXF](../../cad/arc_one/vendor/D70.dxf) and [pattern table](../../cad/arc_one/vendor/D70.csv) use the measured 112 × 22.5 mm axis spacing. The gauge is a comparison blank. Its four nominal round holes do not reproduce the drive's slot shapes. No backplate drilling, fasteners, insulation, thermal path or connector access is approved.

The [motion table](../results/vendor/motion.csv) compares 4 and 8 mm screw leads at the virtual T30 joint ceilings and the existing 3,200 pulse/rev study setting. Maximum demand is 20 kHz with 25 µs half-period for a hypothetical 50% duty waveform. No oscilloscope, load, torque-speed, direction timing or drive-enable test was performed. The [23HS22-2804S drawing](https://www.omc-stepperonline.com/download/23HS22-2804S.pdf) and static envelope cannot establish torque at speed. The [direct electrical interface hold](13-drive-bench.md) remains.

**Recorder limit.** The [QUANTiC data sheet](https://www.renishaw.com/resourcecentre/download/data-sheet-quantic-series-encoder-system--120214?userLanguage=en) L-9517-9778-09-A pages 8 and 15 and the [Mesa 7I95T manual](https://forum.linuxcnc.org/media/kunena/attachments/38637/7i95tman.pdf) page 15 underpin the [clock comparison](../results/vendor/clock.csv). The reciprocal of the minimum edge spacing is a worst-case screen for the stated one-metre cable. Only the 01 option falls below the nominal 3 MHz controller count rate. Q4BCX10D01A is an example code with 1 µm resolution, D termination and selectable reference with line-driven alarm. It is not a confirmed order. Verify actual cable length, scale, magnet, timing and alarm path.

Even this option lists 1,038 ns minimum edge separation versus 10,000 ns between OWLAT2 samples. The [host counterexample](../../firmware/latch/alias_trial.c) sweeps 20 relative timing offsets per burst size through the recorder state machine. In the [partial-capture results](../results/vendor/alias.csv), four transitions returned a zero count in 18 alignments. Three transitions appeared as minus one in 16 alignments. These are constructed examples. They do not predict how often a physical encoder will generate such a pattern. Do not rely on average travel speed or use the present sampler as independent position proof.

## 69–70 · Facility inputs and independent review

Copy [request.json](../results/vendor/request.json) into a private directory outside the checkout. Supply text and paths to local evidence within that directory. Use an individual XML file for GSDML. Missing inputs remain visible. Hashing an attachment records file identity only. [Current intake](../results/vendor/intake.json) has no vendor-specific submissions or site evidence. The [17 independent review rows](../results/vendor/independent.csv) are deliberately unsigned. No independent review has occurred.

```bash
python -m tools.vendor_inputs --sdk
python -m tools.vendor_inputs --gsdml /path/to/ordered-device.xml
python -m tools.vendor_inputs --folder /path/to/private-review
python -m tools.vendor_review
python -m tools.vendor_sheet
python -m tools.verify_station --full
```

The first three commands print reports. Inspect their status fields even when the command completes. Site service, earthing, available fault current, ventilation, protection, machine risk assessment and competent independent sign-off are external inputs. Batch 16 remains outside this software-only review.

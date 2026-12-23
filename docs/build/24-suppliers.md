# Batch 23 · Manufacturer and site dependencies

**All nine phases remain on hold.** The [four review sheets](../results/intake/review.pdf) and [phase checklist](../results/intake/phases.csv) identify what can be checked in software and what must come from the selected suppliers and site. This batch makes no purchase, device connection, installation change or commissioning decision.

## 142–143 · Scanner timing and software

The baseline is the Micro-Epsilon LLT3000-25/BL. The [30xx manual](https://www.micro-epsilon.com/fileadmin/download/manuals/man--scanCONTROL-30xx--en.pdf) lists the model on the cover, field and resolution on pages 22–24, connector options on pages 55–56 and timing on pages 63–64. Request the exact revision's STEP and drawing, the mated cable envelopes for PCR3000-x and SCR3000A-x, and the actual optical configuration. The [MB25 body](../../cad/arc_one/vendor/fit.json) remains a family reference.

The maximum profile rate depends separately on the number of evaluated sensor rows and profile point count. Using the manual's rounded-up row time, the 1,088-row case needs 2,966 µs. A 2 ms repeat rate exceeds that bound. The [matrix comparison](../results/intake/matrix.csv) retains both schedules.

| Evaluated rows | Matrix limit | 2 ms repeat | 4 ms repeat |
|---|---:|---|---|
| 1,088 | 337 Hz | outside | inside |
| 816 | 447 Hz | outside | inside |
| 544 | 664 Hz | inside | inside |

The separate 2,048-point processing ceiling is 4,800 Hz. No smaller field or high-speed mode has been validated for these joints. The 4 ms schedule leaves 1,034 µs against the matrix limit only. It does not budget every exposure, processing, network or host delay. The 32.768 Mbit/s figure counts payload during a burst, excluding protocol overhead. The simulated sensor returns 601 preprocessed heights over a 12 mm crop. It does not convert raw scanner bytes. In the [existing conversion study](../../integrations/scancontrol/registered.patch), the last 16 bytes replace two eight-byte points. The timestamp there is a callback timestamp. The five-bit external exposure tag still needs a separate source and an independent time reference.

The new moving log schema is `openweld.moving.250hz.v1`. Its passive recorder target is `ow_full_field` with the distinct `OWLAT3F` header and 20,000 ± 50 ticks per repeat at 5 MHz. The original targets, 2 ms schema and default log reader remain unchanged. Mixed rates fail. Five observations now span 16 ms. Every observation has its own encoder bracket. The [paired replay](../results/intake/field.json) reconstructed 475 scan and 475 follow exposures using synthetic counts and quiet intervals at the strobes. The maximum 0.0005 mm residual is rounding in that fixture.

Four ordinary or jittered [controller simulations](../results/intake/controller.csv) completed in both byte orders. Sixteen injected failures latched. In the separate [free-running challenge](../results/intake/drift.csv), 96 of 100 fixed-phase trials completed. All 100 drifting schedules rejected an ambiguous edge. The new timing does not resolve clock drift or prove encoder throughput.

Micro-Epsilon's [Linux SDK request page](https://www.micro-epsilon.com/2d-3d-measurement/laser-profile-scanners/software/download/?pt-preselect=2554) lists 1.0.1. The [SAM XL driver](../../third_party/scancontrol/README.md) references 1.0.0. The repeated [link probe](../results/intake/sdk.json) linked Aravis and GLib. Missing llt and mescan prevented conversion linkage. No vendor software was requested by email. A link test alone cannot confirm the driver or physical capture.

## 144 · Torch and collision coupling

The [iWave Robotics instructions](https://manuals.fronius.com/html/4204260434/en-US.html) distinguish PAP and conventional mounting. The conventional assembly includes a TPSi flange, CrashBox, index disc, hosepack holder 44,0350,4721 and conventional TPHP hosepack. Confirm the combination for this gantry with Fronius. The pneumatic option 44,0350,8686 is excluded for the straight 450i. The [CAD portal](https://cad-download.fronius.com/) requires sign-in.

The comparison keeps the existing torch and sensor placeholders. [PAP reference](../../cad/arc_one/coupling/PAP_reference.step) uses the 115 mm diameter and 90 mm length. The conventional CrashBox /i family has a 90 mm body diameter, 110 mm with bellows, a 60 mm length and 1,200 g nominal weight. Its [flange-fixed](../../cad/arc_one/coupling/CONV_flange.step) and [torch-fixed](../../cad/arc_one/coupling/CONV_torch.step) alternatives each leave 30 mm unresolved in the model. The gap is a difference between two provisional interfaces. It supplies no spacer or drilling dimension. Each study reopened as 21 solids with no new intersections in the tested head at rest. The model omits the actual index disc, holder, latch, cable bends and deflected position. M92 has not been changed.

## 145–146 · Fieldbus and controller

The [Fronius RI FB PRO/i manual](https://www.fronius.com/~/downloads/Perfect%20Welding/Operating%20Instructions/42%2C0410%2C2200.pdf) separates copper 4.044.016 from fibre 4.044.017. The copper study expects vendor 0x01B0 and device 0x0320. An [older certification record](https://www.profibus.com/index.php?eID=dumpFile&f=68602&t=f&token=c2167d9cf23357238e6bd83659daafce79fe384e) cannot identify the installed access point, options or firmware. The project still needs the actual GSDML and TIA configuration.

[Siemens lists a phase-out announcement](https://sieportal.siemens.com/en-se/products-services/detail/6ES72141AG400XB0) for the original 6ES7214-1AG40-0XB0 family. Keep its historical price and configuration separate. The [G2 system manual](https://support.industry.siemens.com/cs/attachments/109972011/S71200_G2_system_manual_en-US.pdf), installation section and tables A-25 and A-30, supports the [CPU-only comparison](../results/intake/plc.json) for 6ES7214-1AH50-0XB0. The 80 × 125 × 100 mm unit and 25 mm cooling allowance above, below, each side and at the front leave 140 × 10 × 65 mm total across the three axes of the existing reservation. The 10 mm vertical remainder is shared above and below. Verify the rail, connector access, thermal environment, modules and service loops. The 24 V study changes from 48.48 W to 36.48 W of identified demand with the alternate accessory allowance. Actual loads remain unknown. Recheck all channels including the original analog inputs, network settings, memory and project compatibility using the [migration guide](https://contentpath.siemens.com/en-s71200g2-migration/migration_guide_s7-1200g2). The alternative is unselected.

## 147–150 · Motion, site, review and purchasing

- The [16 motion comparisons](../results/intake/motion.csv) join the existing torque cases and pulse requirements. Z uses 16.666 mm/s in the INI and 1,000/60 in the earlier load calculation. Both RPM columns are retained. The highest modeled Z requirement is 0.86099 Nm per motor at 125 rpm in the 8 mm lead case. No measured torque is supplied. Require the exact drive and motor curve at the proposed operating point, loaded interface evidence and independent scale and alarm verification. Confirm the controller, cable route, encoder order, lead survey and tandem pairing against the [previous selections](../results/vendor/selection.csv).
- The site owner supplies jurisdiction, service, single-line diagram, protection, bonding, environment, ventilation and containment. A local file hash does not verify a facility.
- The [independent review](../results/intake/blank/independent.csv) retains 17 unreviewed items. The [factory and site records](../results/review/acceptance.csv) are unexecuted. Qualified reviewers must separately determine disposition and acceptance criteria.
- The [quote sheet](../results/intake/blank/quotes.csv) retains the 89 historical lines. No supplier quotes have been received. The [market observations](../results/product/market.csv) are separate. The legacy IPC1 is end of life and the PLC is under lifecycle review. Request alternatives separately, preserving order numbers and scope. No supplier was contacted.

## Private evidence intake

Use a fresh private directory outside the repository. The command creates the [blank files](../results/intake/blank/). All inputs stay local. Keep request files and output reports private. Empty values remain missing. Every status remains HOLD even for a complete submission.

```bash
python -m tools.supplier_review --init "$HOME/openweld-private"
python -m tools.supplier_review --folder "$HOME/openweld-private" --as-of 2026-12-23
```

Omit `--as-of` for current quote and review dates. Populate `request.json` with strings or null. Use relative paths inside the same folder for file fields. Preserve the field names and CSV headers. Example conventions below describe the supported study formats. Do not enter example values as supplier evidence.

1. For the scanner, record the actual profile mode, evaluated row count, point count and repeat period in milliseconds. Only the seven tabulated row counts, 2,048 points and 2 or 4 ms are screened. Other configurations require engineering review.
2. Use the vendor XML file for `gsdml_file`. Enter the XML IDs for the access point, module and virtual submodule. The checker supports one declared virtual submodule with 40 bytes per direction directly under a referenced module. It cannot validate the GSDML schema, slot assignment, alternate module layouts or the installed device.
3. For this simulator use `standard-40-little` or `standard-40-big` in `image_and_word_order` and the corresponding `little` or `big` in `byte_order`. Supply `states.csv` in `known_states_file` with independent recordings, unique sample IDs, 80 hexadecimal characters for each PLC input image, and independently confirmed voltage in hundredths and current in tenths. The check compares zero-based bytes 8–9 and 10–11 with at least two distinct value pairs and rejects ambiguous byte order. No output image is transmitted.
4. Provide a single CPU XML export in `controller_export_file` containing the exact compact order number in one text node or attribute. The native project archive is hashed only. Firmware, TIA version and other narrative fields require manual verification.
5. For lead evidence, reference `lead.csv` from `lead_survey_file`. Each axis X, Y1, Y2 and Z needs signed displacement over ten revolutions in each direction and the return error in millimetres. Use only separately obtained survey data. The existing resolver screens 4 and 8 mm leads and requires matched Y axes.
6. In `independent.csv` keep the first five columns unchanged. Attach a local record for each review and supply an ISO date, reviewer and disposition. In `quotes.csv` keep the first six columns unchanged. Fill the remaining four fields together, including an ISO validity date. Do not replace historical part numbers in place. The checker reports missing and expired entries without publishing vendor names, raw images or site data. It does not authenticate signatures or verify CAD semantics.

## Reproduction

Use the [local review environment](18-digital.md). Run from the repository root with the simulation peers built. Use an unused batch output folder. The PDF uses checked-in evidence. The SDK probe requires a trusted local installation. No executable produced by the link probe is run.

```bash
python -m tools.batch23 --out build/batch23
python -m tools.field_trial --out build/field250
python -m tools.edge_trial --full-field --log build/field250/follow.owlat3f
python -m cad.arc_one.coupling --out build/coupling
python -m tools.intake_sheet --pdf build/batch23/review.pdf
python -m tools.vendor_inputs --sdk
python -m tools.verify_station --full
```

With the [Pico SDK and Arm environment](22-encoder.md) configured, build the additional passive review target explicitly. No firmware is flashed.

```bash
cmake -S firmware/latch -B build/full-field -DCMAKE_BUILD_TYPE=Release
cmake --build build/full-field --target ow_full_field
```

The two local cross-builds produced identical 37,340-byte images with SDK 1.1.2 and Arm GNU 10.3.1. The default OWLAT3 binary retained its previous digest. Use `parse(stream, period_ms=4)` for OWLAT3F in [the Python reader](../../openweld/tracking/edge.py). The software timing study cannot confirm scanner validity, physical throughput, electrical compatibility or calibration.

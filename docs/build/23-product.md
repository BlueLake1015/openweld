# Arc One product engineering review · Batches 16–22

Open the [local dashboard](../results/product/dashboard.html) in a browser. It works from a file URL with no network. Use the station slider to inspect lateral or vertical estimates, the third exposure of each burst, assembly envelopes, rejected trials and phase records.

**Engineering hold.** The [70-phase register](../results/product/phases.csv) distinguishes 12 software deliverables, 22 studies, 29 partial items and seven external blocks. A study supplies measurements from an experiment or model. Partial items still need engineering. The seven blocked steps are torch mounting, transmission selection, electrical protection, drive compatibility, scanner SDK, fieldbus configuration and supplier pricing. The register does not clear any of the [17 commissioning requirements](../results/station/evidence-template.csv). No machine connection, powered trial or weld was attempted.

## Reproduce the review

From the repository root on the [review host](18-digital.md), use a new checkout or the source archive. The installer uses the network for dependencies. A full rebuild compiles the software peers and runs the test suite. For repeated runs activate the existing environment. The local check runs one completed pass and one deliberately late acquisition in a temporary in-memory desk. It reports file hashes and never changes the job database.

```bash
bash tools/install_review.sh
source build/review-env/bin/activate
python -m tools.desk_check
python -m tools.verify_station --full
python -m tools.desk
```

The full check replays synthetic tracking, access and clearance calculations, electrical and controller checks, and regenerates the dashboard using saved evidence. The following are separate checks with additional inputs.

- The [dependency table](../results/product/dependencies.csv) records the metadata and local notice paths for 72 Python pins. Regenerate with `python -m tools.product_materials --licenses --out build/materials`. Review missing declarations, external toolchains, PyTorch, datasets and [third-party terms](../../LICENSES.md) separately.
- [Firmware build](../../tools/firmware_review.sh) uses the [encoder environment](22-encoder.md). With the Pico SDK path and Arm toolchain configured, run `bash tools/firmware_review.sh > build/repeated.csv`. The two clean builds on the same host used SDK 1.1.2 and Arm GNU 10.3.1. All six [binary pairs](../results/product/firmware.csv) were byte-identical. No device images are distributed.
- From a clean Git checkout, `python -m tools.review_bundle /tmp/OpenWeld-source.zip` creates a source export. Use an unused filename. From its extracted openweld directory run `sha256sum -c TRACKED.sha256`. Keep private quotes, vendor CAD, access policies and site databases outside source exports.

## 16 · Vision evidence

The [glare experiment](../results/product/glare.csv) trains a compact segmentation network with a fine-scale skip connection and wider context. Input is a single greyscale channel. Crop translation, horizontal reflection, gain changes, clipping, synthetic blooms and hot pixels vary during 800 CPU optimizer steps. The experiment exports counts and scores only. The diagnostic model is separate from controller software.

| Mean seam mask IoU, 100 held frames | Prior augmented trees | New model |
|---|---:|---:|
| Unmodified | 0.443392 | 0.613705 |
| Same simulated glare and hot pixels | 0.051852 | 0.554397 |
| Glare plus a circular 14-pixel shift | — | 0.551057 |

The unaugmented tree baseline scored 0.519277 on clean frames. A fixed-position prior scored 0.380161. Uniform and isolated bloom controls produced no positives. The 100 training frames and 100 later frames have no byte-identical JPEGs in common, but share a camera and may be strongly correlated. See the [earlier comparison](../results/validation/external.json). Pixel overlap gives no tool accuracy in millimetres.

The [stripe benchmark](../results/product/ridge.csv) adds local continuity and rejects weak isolated responses. Each value below counts columns within five vertical pixels, including misses in the denominator. The two line-annotation splits sample the middle 60% of each segment. The ten UNLS masks use only columns with one contiguous segment.

| Image source | Images | Prior | New | Columns |
|---|---:|---:|---:|---:|
| SeamTracking exp_ori test | 441 | 66,123 | 66,903 | 87,618 |
| SeamTracking exp_ori validation | 222 | 32,815 | 33,311 | 44,256 |
| UNLS examples | 10 | 11,309 | 11,501 | 14,703 |

One test frame duplicates another in greyscale. Excluding the repeated frame gives 66,708 of 87,418 against 65,944 previously. The separate zj2 set was excluded because all 101 JSON files reference 0.bmp and contain identical shapes. The UNLS samples are examples, far too few to establish generalization.

Reproduce with locally obtained data at the pinned revisions. The [TIG pipe dataset](https://github.com/ruleilong/tig-welding-dataset/tree/bed7fed3eea64c15aa5a181bf365f1d32c9fb918) provides the image and mask directories. [SeamTracking by Zhaoqi Chu et al.](https://huggingface.co/datasets/xmuczq/SeamTracking/tree/4fe19470f5a4548e9c85bf3b461d90bacd0aae9b/exp_ori) provides the test and validation splits, credited under CC BY 4.0. [UNLS-Net by Yixiang Dai et al.](https://github.com/Ryan-DAI01/UNLS-Net/tree/8abb981da52220215930361f6b304244501db529/examples) provides example image-mask pairs. No external images or new trained TIG weights are bundled. The separate [zero-gap heat and displacement dataset](https://pmc.ncbi.nlm.nih.gov/articles/PMC11914272/) was unsuitable for a visible seam centre benchmark.

```bash
python -m tools.stripe_trial /data/exp_ori/test /data/exp_ori/val /data/UNLS-Net/examples --out build/vision
# Use a separate CPU Torch environment for these two commands.
python -m tools.glare_trial /data/tig-welding-dataset --out build/vision
python -m tools.fusion_trial --out build/vision
```

The Torch run used Python 3.15, Torch 2.15.0+cpu, NumPy 2.5.5, Pillow 13.0.0, pandas 3.1.1, SciPy 1.18.1 and scikit-learn 1.9.1. Fusion also requires the pinned Robotics-Research sample scans in the [optional sources](../../hardware/arc_one/README.md). Compare generated input hashes and counts before comparing scores.

**Detector choices.** On 300 new synthetic groove profiles, [blending](../results/product/fusion.csv) worsened mean error on the same accepted subset at each of three reflection levels. Only 13 of 60 recorded profiles passed agreement and they lack reference roots. The geometry check stays mandatory. None of the 300 flat controls passed. The [trapezoidal model](../results/product/trapezoid.csv) located 200 of 200 clean synthetic flat-bottom grooves, recognized 200 flat margins and rejected all 600 partial, tack and excessive tilt cases. Material transfer remains untested.

**Zero gap remains unresolved.** The [contrast trial](../results/product/contrast.csv) found 240 of 240 strong dark lines and 174 of 240 faint lines. Blanks, competing lines and two-frame flashes produced no locations. A simulated prior with 0.025 mm noise and a 0.15 mm gate rejected 240 scratches displaced by 0.6 mm. It accepted 237 of 240 scratches displaced by 0.09 mm. A persistent optical line can still be the wrong feature. An unmarked flat seam supplies no height cue.

## 17 · Tracking comparison

[ResidualReview](../../openweld/tracking/residual.py) estimates lateral and height changes relative to the offline scan, predicts in distance, weights fresh measurements by confidence and rejects discontinuities. The score is a heuristic. Timing, identity and count registration of saved bursts remain in [MovingReview](../../openweld/tracking/moving.py). Loss closes the section. Retrospective review can flag four consecutive coherent observations for a fresh survey. It cannot restore a rejected pass, interpolate a gap or resume motion.

- [384 simulated passes](../results/product/endurance.csv) cover 73,728 samples, 64 shared seeds, three mean feeds and two delay ranges. Mean per-pass YZ RMS was 0.349448 mm for the scan alone, 0.016162 mm assigning observations to the callback position, 0.012619 mm with capture registration and 0.009414 mm after filtering. Callback displacement uses a constant local speed approximation. Reused noise across timing scenarios allows paired comparisons.
- On the much quieter [saved 80 stations](../results/product/residual.csv), filtering increased RMS from 0.000766 to 0.001091 mm. The estimator stays diagnostic. The dashboard compares estimates against synthetic truth and leaves the intentional gap empty.
- [Bow sensitivity](../results/product/bow.csv) interpolates eleven simulated survey points across the coupon. The worst gap changed from −0.333378 mm to +0.344599 mm over the modeled compensated cases. The calculation changes relative clearance against previously deposited strips. It assumes the bow shape and omits actual cooling, shrinkage, motion feasibility and process effects.

## 18 · Mechanical assembly review

Obtain the optional Arc One sources and see the [supplier CAD review](21-vendor.md). Use a new destination. The local generator verifies the pinned manufacturer archives and the donor inventory. Manufacturer geometry stays outside Git.

```bash
python -m cad.arc_one.master build/M92-cell.step.zip --fetch --out build/master
python -m tools.access_review --out build/access
```

1. Check the [assembly manifest](../results/product/assembly.csv) against the [round trip](../results/product/assembly.json). There are 1,233 retained solids and 147 additional references containing 211 solids. Compare the donor shifts and tip in the assembly record before overlaying the model. Dimensions are millimetres. CAD Y points up and CAD Z runs opposite pilot Y.
2. Review the [T30 head](15-head-conversion.md) with the MB25 family body replacing the sensor envelope. S06 reserves air-knife space. T31 is a blank, and the torch and coupling are placeholders. Obtain the actual insulated mount, cooling and gas connections, connector service volume and optical package. No hole pattern is released for the coupling.
3. Review the relieved F17C stops on the F12 deck, C10 X carrier, C12 trays and G14 leaves against the [service drawings](../../cad/arc_one/service/service.pdf) and [fixture sensitivity](../../cad/arc_one/service/fit.csv). Confirm stock, screw leads, guide family, engagement lengths, tolerances, flex support, bending radii and retention. The [vibration table](../results/product/vibration.csv) applies assumed damping and a 10 µm harmonic base input to the ideal beam's first mode. It is a sensitivity calculation only.
4. Compare the D70 gauges and four drive models with the backplate and terminal reservations. Bracket retention, cabinet cable access, service clearances and losses are unresolved. Mutually exclusive alternatives are separate studies.

The STEP check found no positive intersections involving added references above its threshold at the reference pose. It omits internal contacts within individual imported components and pre-existing donor pairs. The [travel screen](../results/product/travel.csv) retains 298 donor box candidates and five conservative Z service candidates. Removing common X/Y translation leaves three nominal contact planes and three separated pairs across all six Z pairs in the [local check](../results/product/service.csv). The [door study](../results/product/doors.csv) bounds each one-degree rotation interval from 0 to 75 degrees using a chord error allowance. Eight lug and pin pairs and eight backing plate and upright pairs need review. The calculation holds other equipment at reference and excludes moving leaf against moving leaf. It cannot establish full swept clearance.

## 19–20 · Electrical and control review

Start with the [cabinet sheets](../../hardware/arc_one/cell/CAB3/harness.pdf). The [32 signal positions](../results/product/signals.csv) and [16-channel bench trace](../results/product/channels.csv) map logical identities only. Check both conductor identities and terminal references. Keep bench fixtures separate from plant circuits. Drive compatibility, encoder alarms, supervised inputs, branch protection, bonding, EMC, supply service, conductor sizes and cabinet thermal design are open.

- [Power sensitivity](../results/product/supply.csv) uses assumed nominal capacities of 120, 15 and 150 W and varies additional demand and derating independently. Seven of 36 scenarios exceed the assumed budget. Unspecified loads remain open even with a positive margin.
- [Monitor injection](../results/product/diagnostics.csv) exercises 288 Boolean cases. A second healthy reading exposes the modeled stuck-high cases. Forcing it high or mirroring the first reading conceals 27 cases each. Actual independent fault coverage has not been measured.
- Run `bash hardware/arc_one/cell/verify.sh` with KiCad 10. The local run reported zero configured violations across ten schematics and seven boards, zero unconnected items and zero parity issues. The packaged CLI warned that its API schema file was missing. The [plot comparison](../results/product/boards.csv) checked the expected review files and matched all 380 plated and 28 nonplated hole coordinates and diameters. It supports the existing unrotated footprints and round drill format. Copper artwork equivalence and manufacturer capability are unverified.
- The passive supervisor bench accepts `SIM DIAG` and reports scan count, longest interval in milliseconds, invalid current count and digital mask change count. Counters are unsigned 32-bit since boot. These diagnostics do not actuate outputs.
- [Free-running OWLAT3 tests](../results/product/async.csv) stagger four virtual quadrature channels at 5,000 or 25,000 transitions per second. Fixed phase completed 96 of 100 schedules. Adding two 200 ns ticks per exposure led to an ambiguous edge in all 100 drifting schedules. These are designed stress cases with ideal drain. The recorder rejects ambiguous timing. Do not treat quiet-window playback as proof of asynchronous operation.
- [Transport tests](../results/product/transport.csv) injected eight failure modes at three stations each before the LinuxCNC and IEC simulation. All 24 latched fault 3 in phase 90 and resisted 100 held restart attempts each. The actual scanner SDK, GSDML, commissioned PLC project, Mesa I/O and independent physical motion records remain outstanding.

## 21 · Local jobs, calibration and recovery

Use a distinct designer, reviewer and operator. In the demo these are temporary identities. The desktop's Diagnostics tab compares the latest two saved revisions of the selected job and summarizes workpieces and alarms. Use the tracking dashboard for the bundled experiment and Run review for saved job traces.

1. In Teach and calibration, load the synthetic reference and inspect held-out errors. Check the serial and coordinate convention, then project a point from a virtual pose. Save a draft and compare revisions. The point is an annotation at fixed orientation. An installed system requires independent references and repeated measurements at each lead.
2. For a persistent desk, map local Unix login names to roles in a private JSON object. The administrator role can migrate a copy and cannot approve or run jobs. The policy is local and cooperative. Anyone with database file access remains outside this role model.
3. Before migration, create a snapshot. Use a new name for each output. Compare the part, mode and alarm summaries after restoring. The upgrade creates version 1 with additional indexes and verifies the report before publishing the copy. Existing version 0 databases remain usable. For rollback reopen the original.
4. For late, missing or rejected data, examine the recorded burst, timestamp, serial, tags, before and after counts and rejected station. For an ambiguous recorder edge keep the failed run separate. For mismatched job provenance retain the database and compare with a known backup. For mechanical interference inspect the named pair, position and assembly revision. Record the finding in History and service. Service entries do not change commissioning status.

```bash
python -m tools.desk --db jobs.sqlite --roles roles.json
python -m tools.desk_copy jobs.sqlite backup.sqlite
python -m tools.desk_copy backup.sqlite restored.sqlite
python -m tools.desk_report restored.sqlite
python -m tools.desk_report restored.sqlite --upgrade-copy indexed.sqlite --roles roles.json
```

## 22 · Purchasing and acceptance

**IPC1 is end of life.** The [Advantech ordering table on page 3](https://advdownload.advantech.com/productfile/PIS/UNO-2484G/file/UNO-2484G_DS%28060523%2920230605143131.pdf#page=3) places UNO-2484G-7531AE in its discontinued group. The [later ordering sheet](https://advdownload.advantech.com/productfile/PIS/UNO-2484G/file/UNO-2484G-V1_DS%28072425%2920250724202620.pdf#page=3) lists UNO-2484G-7531BE and the 96PSA-A150W24T2-4 adapter. Keep both as review options. The single-stack 200 × 140 × 40 mm dimensions fit the nominal reservation and the family maximum remains 95.2 W. LAN B–D change from Intel to Realtek. Recheck driver support, timing under load, storage, ports, adapter mounting, cable clearance and cooling before selection. Keep the legacy IDs in the frozen baseline so old records retain their meaning.

The separate [market observations](../results/product/market.csv) include a [BE catalog listing](https://www.westercom.eu/en/compact-embedded-box-pc/5263/advantech-uno-2484g-7531be.html) and a [four-motor scenario](https://www.omc-stepperonline.com/nema-23-bipolar-1-8deg-1-26nm-178-4oz-in-2-8a-2-5v-57x57x56mm-4-wires-23hs22-2804s). They have different currencies, tax bases and configurations. Do not combine them with each other or the baseline totals. No vendor was contacted.

The [takeoff](../results/product/takeoff.csv) links 40 of 89 equipment lines to related added CAD references. Several references can represent one purchase. Unmatched mechanical lines include E10, F15, F16, T35–T38, F18 and G15. The [placement list](../results/product/placements.csv) covers 165 positions across seven designs. Multiplying by the bench study quantities gives 246 fitted positions after excluding ten unpopulated positions. Sixty-three non-DNP design positions lack both a listed part identifier and a candidate. Supplier lifecycle, substitutions, orientation and footprint checks remain open.

Avoid adding component detail to assembled board prices or summing alternative configurations. Eight lines carry historical catalog amounts. There are no supplier quotations. Fill a private copy of [quotes.csv](../results/review/quotes.csv), then use `python -m tools.release64 --input /path/to/quotes.csv` to check completeness and expiry.

Use the [failure review](../results/review/fmea.csv) to assign owners and document the independent risk assessment. The [factory and site forms](../results/review/acceptance.csv) reserve approved criteria, revision, witness and results. All 34 records remain unexecuted. Obtain [supplier and site inputs](../results/vendor/request.json) for Batch 23. Prototype commissioning and welding qualification remain outside this software-only review.

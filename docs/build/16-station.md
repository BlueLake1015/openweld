# Arc One software station

Open the downloaded [station review](../results/station/station.html) locally to play the normal pass, inspect each virtual fault, follow the curved seam and compare detection methods. The separate [3D viewer](../results/travel/viewer.html) shows previously recorded controller playback. Neither page sends commands.

**This build is for simulation and software review.** There is no field controller, hardware authorization, live welding request, or calibrated industrial process recipe. Keep the physical equipment disconnected. The [T30 travel restrictions](15-head-conversion.md) and [commissioning holds](17-acceptance.md) still apply. The unrelated PAROL6 hardware commands elsewhere in this repository are outside this workflow.

## Build the local desktop

Use Linux with Python 3.11 or newer, Tk, a virtual environment, a C/C++ toolchain, Make, Autoconf, Automake, Flex and Bison. Git is needed if the MatIEC source is absent. The desktop and the acceptance runner operate from the repository root. The following commands create a project-local environment. Python package installation requires access to the dependencies or a local wheel cache.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
bash tools/build_station.sh
python -m tools.desk
```

[Build script](../../tools/build_station.sh) uses a built compiler at `MATIEC` if set. Otherwise it builds the bundled source in the engineering ZIP or fetches the [pinned MatIEC revision](https://github.com/beremiz/matiec/tree/dd35fae5004b5c678a8e31d0afe96fd504f7166b) into `build/matiec`. If a previous build directory belongs to another configuration, use a fresh checkout. The script runs the native motion checks, process regression and a coupled smoke test. It performs no driver installation. The tested host used Python 3.12. Without a display, use the verification commands in the [acceptance guide](17-acceptance.md).

### Run a review job

1. The default **Temporary demo** uses a private, in-memory database. As designer, select a profile, virtual job 1–1000, seed and byte order. Choose **streamed groove** for the coupled test. The five other profiles use the earlier [staged planner and PLC review](14-dry-acceptance.md).
2. In **Teach and calibration**, use the simulated axis buttons and record points. The T30 bounds are X 75–250, Y 285–295 and Z 98–130 mm. The screen checks box candidates involving added parts. It does not establish a safe path. Points are annotations and never change the trial trajectory. Load the sample fiducial file or another compatible survey and inspect the check error. The fit is attached as evidence and does not change the simulator.
3. Save a new revision. A new draft supersedes the older revision. Switch to reviewer, select the revision and review it. The author cannot approve their own revision. Editing fields never modifies the saved job.
4. Switch to operator. Choose a workpiece label and a case. Run the simulation. A latched case is complete as a fault experiment, with no accepted targets. Each trial starts new controller and PLC instances. No trial resumes a previous trajectory.
5. The history tab filters events, records service notes and exports a snapshot to a new JSON file. The counter reports simulated runs since the last note. It is not a maintenance interval. Export before closing a temporary demo.

For persistent local use, supply a SQLite path and a JSON object mapping Linux login names to `designer`, `reviewer`, `operator` or `observer`. Unlisted users see observer mode. A minimal example is `{"designer01":"designer","review01":"reviewer","operator01":"operator"}`. Each user starts the desk with their own OS login and a common database and mapping.

```bash
python -m tools.desk --db /path/to/review.sqlite --roles /path/to/roles.json
```

The [workflow](../../tools/workflow.py) stores job snapshots, digests, authors, reviewers, workpiece IDs, fault results and UTC event times. It checks the current revision again before recording a run. Keep the mapping and database under appropriate local file controls. This is a cooperative review workflow. A user who controls the files can change them. The digest does not provide production access control or an immutable audit log. Back up the closed database before upgrading and verify the restored copy by comparing revision and run counts. Use separate files for these records and the earlier dry acceptance database.

## Coupled motion and process simulation

[Trial generator](../../tools/station_trial.py) · [Native loop](../../motion/sim/station.c) · [Virtual peer](../../firmware/process_sim/peer.c) · [IEC function block](../../firmware/process_sim/process.st) · [Case results](../results/station/stream.json) · [Normal trace](../results/station/stream.csv)

The first sweep reconstructs a curved Y/Z baseline. Four flat stations at either end establish the seam limits. During the second sweep, virtual carriage position changes the optical profiles. The receiver pairs a 2,048-point cloud and witness in alternating order. It estimates the root, checks timing and publishes one relative correction per station. The 60 mm scanner lead at 3 mm/s represents 20 seconds of delay before the tool reaches an observed station. The workpiece does not evolve between observation and arrival in this model.

The motion process advances a virtual millisecond at a time. X is ideal and quantized. The two Y drives and Z use separate first-order time constants of 8, 13 and 10 ms and 1 µm rounding. A complete initial baseline is available. The measured changes arrive causally with synthetic delays of 6–74 ms. LinuxCNC external offset planners operate on memory-backed pins. The C process communicates with the virtual process model through the Python coordinator. No realtime host deadlines or physical brake dynamics are being measured.

The compiled PLC block runs at a virtual 10 ms interval. A simulated power source consumes the previous internal request and responds with selected feedback fields. The [RI FB PRO/i manual](https://www.fronius.com/~/downloads/Perfect%20Welding/Operating%20Instructions/42%2C0410%2C2200.pdf) describes the Standard image and job mode on English pages 67–82. Two 40-byte arrays are confined to the virtual peer. Only the test subset is implemented. No PROFINET stack, GSDML import, power-source network session or safety function is included. Diagnostic requests are cleared on a fault. A motion rejection is supplied to the next simulated PLC cycle. A process fault terminates the virtual motion loop. A diagnostic termination has no physical stopping authority.

Trace rows are sampled at 10 ms. X, Y1, Y2 and Z are in mm. Acknowledgements count all 95 observations, including margins. Each successful trial has 87 visible targets. Case phase arrays contain virtual milliseconds, phase, fault, ready, request, centivolts and deciamps. The error metric interpolates recorded encoder values at each target X and compares them with the injected second-pass root. The two nominal runs pair different noise seeds with different word orders. The earlier 220 runs cover both orders with identical input jobs.

## Register saved optical and encoder observations

The [reader](../../tools/register.py) accepts a local JSON Lines file, optionally gzip compressed. Try the two synthetic recordings in [brackets](../results/station/brackets/). Output paths must be new.

```bash
mkdir -p build/registration
python -m tools.register docs/results/station/brackets/scan.jsonl.gz \
  --out build/registration/reference.json
python -m tools.register docs/results/station/brackets/follow.jsonl.gz \
  --baseline build/registration/reference.json --out build/registration/review.json
```

The first row contains schema `openweld.brackets.v1`, the [shadow configuration](12-streaming-station.md) and a survey with run ID, serial, first full counter, common clock identity and four signed axis gauges. Each remaining row contains `cloud`, `exposure`, `before`, `after` and `received_ns`. See the [fixture generator](../../tools/registration_trial.py). The encoder snapshots contain consecutive sequence numbers, common-clock nanoseconds, relative counts for X, Y1, Y2 and Z, validity and an alarm mask. Every optical record must carry the full exposure ID and a digest associated at the source. Arrival order cannot establish identity.

The [registration code](../../openweld/tracking/registration.py) checks brackets no wider than 1.1 ms, sequence, identity, gauge range, alarms, count changes, skew and timing. It linearly interpolates only between bounding samples. It rejects the remainder of an invalid pass. These are pilot screens. The synthetic input uses an ideal shared timebase. Using the same clock name does not synchronize devices. This reader cannot recover absent exposure data from the SAM XL callback. The [vendor SDK](https://www.micro-epsilon.com/2d-3d-measurement/laser-profile-scanners/software/download/) and a validated exposure source remain external.

## Curved paths and calibration

[Example survey](../results/station/fiducials.json) · [Input](../results/station/curve.json.gz) · [Result](../results/station/curve-review.json) · [Algorithm](../../openweld/tracking/spatial.py)

```bash
python -m tools.spatial_trial --input docs/results/station/fiducials.json --out build/cal-review.json
python -m tools.spatial_trial --input docs/results/station/curve.json.gz --out build/curve-review.json
```

Each survey row contains sensor XYZ followed by reference XYZ in the tool frame, all in mm. Provide six or more spread-out fit points and at least three distinct independent check points. The solver estimates a proper rigid transform by singular value decomposition and rejects either peak error above 0.05 mm. It verifies coordinates and residuals. It cannot certify survey independence.

The spatial recording uses `openweld.spatial.v1` with that calibration and ordered stations. Each includes an ID, time in seconds, serial, right-handed 4×4 tool-to-work transform and three already registered 1,201-sample height arrays at 0.02 mm pitch from −12 to +12 mm. The fitted root is sought within ±6 mm of centre. Two profiles must agree in the same station. Clipping, multiple valleys, inconsistent poses and missing stations can reject a run. No station is fabricated across a gap.

The solver returns root points, arc lengths, tangent/lateral/normal frames, three geometric layer previews and two illustrative return paths. Layer height varies with measured groove depth. The relative fill index is depth divided by 1.5 mm. There is no deposition model or process adjustment command. The curved example reverses X and assumes a rotating view. It exceeds the fixed T30 study volume. The 3-axis gantry cannot execute those orientations. Return previews are unchecked for collisions.

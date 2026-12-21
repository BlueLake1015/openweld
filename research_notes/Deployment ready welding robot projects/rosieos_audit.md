# RosieOS-public (advanced-metal-research) deployment-readiness audit, as of 2026-12-21

Method. Metadata came from `gh api repos/advanced-metal-research/RosieOS-public` (and `/contributors`, `/releases`, `/tags`, `/branches`, `/issues?state=all`, `/pulls/1`, `/pulls/2`, `/forks`, `/actions/runs`) on 2026-12-21. The repository was cloned read-only into `/tmp/owresearch3/RosieOS-public` with hooks disabled. Nothing was built, installed or run. Files were read with `git grep`, `sed` and one isolated `python -I` JSON reader run from outside the clone. Head inspected: `main` = `edd2a5a1d3374ff51ccd559316e98199f9c72cb9` (2026-11-22), 2,691 tracked files. In the links below, `…/blob/edd2a5a/` stands for `https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/`. The company's documentation site was read through `https://advancedmetalresearch.com/docs/llms-full.txt` (906 KB, all 53 pages). Its pages say "Last updated: 2026-12-18" and cite line numbers in the **private** repository `advanced-metal-research/RosieOS`. The site, the YC page and the product pages were read with WebFetch.

Scoring uses the same rubric and rule as `deployment_readiness_audit.md`: 11 criteria scored 0–2, maximum 22. On the six hardware-bound criteria, 2 requires the feature to be complete and exercised on real hardware. The subset is {real welds, offline, online, power source, safety}, maximum 10.

## Q1. Are the discovery note's claims true when checked against the files?

### Takeaway
Every claim in the discovery note holds, with three corrections. (1) Weave is designed and can be authored, but it is **not executed**: the motion planner plans only the seam centreline. (2) The arc-on output is not merely "generic". A dedicated torch-class output exists, and it is **refused at every layer**. (3) Real cells and the full history are private, and the public mirror has had no update since 2026-11-22, while the docs site already describes newer private code.

### Cited Findings
- **Scope.** The README describes "Software for one Rosie welding cell: the native realtime controller, the motion servers, the weld planner, offline programming (OLP), the Steam Deck teach pendant, the bus, the robot descriptions and the deployment tooling", deployed onto "the operator PC, the Jetson, the RevPi and the Steam Deck". — [README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md)
- **EtherCAT real-time controller with lease and fence: confirmed.**
  - `rosie-rt-core` is "the C++ cyclic daemon: it owns drive state and final output permission, using IgH EtherCAT on PREEMPT_RT Linux". The Go adapter `rt-control` owns "one expiring controller lease, an independent jog lane, and prepared trajectory/program handles". — [rt-core/README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/README.md)
  - "`rt-control` admits **one controller at a time** under a lease and fence. Remote consumers connect over mutual TLS (`:8443`)". — [README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md)
  - The core runs at 1 kHz (`cycle_ns` 1000000). — [rt-core/config/cell-io/simulation.json](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/config/cell-io/simulation.json)
- **CAD/STEP-to-weld planning: confirmed.**
  - The pipeline is "STEP → 1. topology → 2. joint detection → 3. weld program (THE CONTRACT) → 4. planning: positioner, redundancy, collision, sequencing → 5. trajectory". — [weld_planner/v1/docs/GOAL.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/docs/GOAL.md)
  - The pixi tasks include `topology`, `detect` ("Detect weld joints from a STEP file"), `orient` ("Search the angle lattice: the work and travel profile that welds the most arc"), `clearance`, `occlusion` and `access`. — [weld_planner/v1/pixi.toml](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/pixi.toml)
- **Collision checks: confirmed, and fail-closed.**
  - The Tesseract/TrajOpt environment: "Missing it, classic planning is refused rather than run without collision checks". — [README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md)
  - The weld planner writes an `.rdt` "only when every seam and every connecting move has a verifier PASS: collisions, penetrations and limit violations are all zero; no check is left unverifiable; the seam tracking certificate is within tolerance". — [Safety model (docs)](https://advancedmetalresearch.com/docs/get-started/safety-model)
- **Weave: designed, not executed (correction).**
  - The design document exists. — [WEAVE-AND-VERIFICATION.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/docs/motion/WEAVE-AND-VERIFICATION.md)
  - The planner, however, says: "A seam that weaves is planned as its centreline, because this planner does not handle weave". It emits the note "seam … weaves … which this planner does not expand, reserve mobility for, or verify -- it plans the centreline" (lines 29–30 and 272–277). — [weld_motion_planner/io/plan_request.py](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/python/weld_motion_planner/io/plan_request.py#L29-L30)
  - In OLP, "GradientOS has no weave implementation; this is new authoring intent … `weaveDwellMs` is stored and round-tripped but not yet rendered or executed". Also: "torch angles and weave are authoring intent + visualization today. They are not yet consumed by Tesseract planning … or by physical weld execution." — [offline-programming/v1/docs/WELD_AUTHORING_UI.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/offline-programming/v1/docs/WELD_AUTHORING_UI.md#L77-L96)
- **OLP UI: confirmed.** A Go server (`:8794`) and a Vite UI (`:5189`) provide "CAD-to-weld authoring (rails by default), taught MoveJ/MoveL/MoveC waypoints, TCP motion profiles, and direct machine control of a selected cell: Home, Arm, jog, Load, Play". — [README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md)
- **Steam Deck pendant: confirmed, unqualified.** `rosie-pendant-v5` is a Qt 5.15 app that runs OLP's own TypeScript in QJSEngine. The README marks it "Checkpoint: not yet qualified on physical input or real motion". — [README.md L94](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md#L94); [steamdeck/real/v5/README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/steamdeck/real/v5/README.md)
- **Release and rollback tooling: confirmed.**
  - `realtime-core release --manifest $CELL --commit <sha>` performs "lock, build, test, deploy, verify, timings", with tiered deploys, automatic rollback and "Published release tarballs remain the rollback path for installed cells". — [README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md)
  - `tools/robot-stack-release/` holds `bundle.py` and `prepare.py`. `releases/robot-stack/next/release.json` is marked "Draft only … No robot execution or physical claim". — [release.json](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/releases/robot-stack/next/release.json)
- **"Tracking" is a plan-time certificate: confirmed.**
  - "`verify.certify_tracking` proves the electrode stays within `tolerance.position_mm` of the seam at every instant". — [issue 0008](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/docs/issues/0008-a-curved-weld-line-cannot-be-tracking-certified.md)
  - The docs: "The word 'tracking' in the weld planner means something else. It is the **tracking certificate**: a geometric bound on how far the planned tool centre point (TCP) may deviate from the seam model. The default tolerance is 0.5 mm … It says nothing about where the real seam is." — [Process I/O and sensing (docs)](https://advancedmetalresearch.com/docs/concepts/process-io-and-sensing)
  - In the motion architecture, "Seam tracking (the 5 pinned DOF): projection, not penalty" is an optimiser constraint on the seam model. — [ARCHITECTURE.md L236](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/docs/motion/ARCHITECTURE.md#L236)
- **Arc-on: a torch-class output that is refused (correction to "generic DO").**
  - "Torch output (arc on/off) | **Refused** everywhere". — [Process I/O and sensing (docs)](https://advancedmetalresearch.com/docs/concepts/process-io-and-sensing)
  - The dense daemon refuses any program with torch samples: `native_torch_unsupported` / `remove_torch_samples`. — [rt_control_executor.hpp L154](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/motion-server/joint-trajectory/v1/src/rt_control_executor.hpp#L154)
  - Generic OLP I/O rows: "the planner gives the row a 0.05 s dwell with the output switched on its first sample … Simulation-tested only (2026-10-12)". — [offline-programming/v1/README.md L69](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/offline-programming/v1/README.md#L69)
- **CUDA GPU: confirmed, with a CPU exception.**
  - `[feature.motion.system-requirements] cuda = "12"`. — [pixi.toml L77](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/pixi.toml#L77)
  - CAD weld planning "Needs the GPU planner: weld search and free-space search use Warp". A `motion-cpu` aarch64 environment exists only as a "Loopback CPU planner for taught moves". — [OLP README L68](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/offline-programming/v1/README.md#L68); [pixi.toml L140](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/pixi.toml#L140)
  - The docs: "The `motion` environment needs an NVIDIA GPU with CUDA 12 or later". — [Run the weld planner (docs)](https://advancedmetalresearch.com/docs/guides/run-the-weld-planner)
- **Company EtherCAT servo arms: confirmed.** Covered under Q4.

### Inferences
- The discovery note's summary ("most deployment-shaped open welding stack … still an offline/teach-and-play system") is accurate. Its feature list, however, overstates weave (authoring only) and understates how firmly the arc is blocked (deliberately refused, not just generic).

### Gaps
- None of the code was executed, so claims about runtime behaviour rest on the repository text, its tests and its docs.

## Q2. Is there any sensor-based correction during welding (laser, camera, arc voltage or current, touch sensing, seam search), even partial or behind flags?

### Takeaway
**No.** The code has no runtime seam sensing and no path correction of any kind, and the vendor's own docs say so explicitly. Every search hit for "seam", "track", "laser", "scan", "touch", "arc", "correction", "offset" and "servo" resolves to one of these:
- CAD-side geometry ("seam search" = an offline torch-angle search on a CAD seam);
- the plan-time tracking certificate;
- servo following-error ("tracking lag");
- deferred-design notes.

The camera service is view-only. The company sells seam tracking (±0.20 mm), weld-pool imaging and arc-sound fault detection as a **paid, proprietary "welding intelligence" skill** that is not in this repository.

### Cited Findings
- **Official status, docs 2026-12-18:** "RosieOS moves the robot. It does not yet run the welding process." The capability table reads "Seam tracking and sensing (laser, vision, touch, through-arc) | **Not implemented**". The same page says: "RosieOS has no laser, vision, touch or through-arc sensing, and no runtime path correction. The robot follows the planned trajectory exactly." — [Process I/O and sensing: current status](https://advancedmetalresearch.com/docs/concepts/process-io-and-sensing)
- **In-repo statement:** "Ramp portions at weld start/stop still exist; there is no power-source handshake, arc sensing or commissioned run-in/run-out in this release." — [steamdeck/real/v5/docs/IO_WELD_IMPLEMENTATION.md L86-87](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/steamdeck/real/v5/docs/IO_WELD_IMPLEMENTATION.md#L86-L87)
- **Seam tracking is deferred in the contract.** Under "Deliberately deferred": "**Seam tracking and touch sensing** — the SteamDeck program model has both. They are a runtime correction to the taught path, so they are arguably planner or execution concerns, but the *intent* to use them may belong here." A grep of the current program schema (`robot.v4.program.v2.schema.json`) found no touch-sensing or seam-tracking fields. — [weld_planner/v1/schema/SEAM-MODEL.md L529](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/schema/SEAM-MODEL.md#L529)
- **Arc voltage and current are reserved, unimplemented fields.** The program schema says: "RESERVED. Everything the power source needs (arc voltage, current, wire feed, gas, ignition, crater fill, run-in and run-out) will live here once designed." The OLP field spec says: "Until then the block must be empty; the power source keeps its own settings." — [robot.v4.program.v2.schema.json L2219](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/steamdeck/real/v4/contracts/programs/robot.v4.program.v2.schema.json#L2219); [field-specs.ts L103](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/offline-programming/v1/ui/src/program-v2/field-specs.ts#L103)
- **"Seam search" is offline.** `rosie seam search` means "Search torch angles on a seam (or --all): clear, partial (clear runs) or blocked". — [cli/v1/README.md L204](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/cli/v1/README.md#L204)
- **The camera is view-only.** `cell-camera/v1`: "A view-only camera service … It has no robot or cabinet interface." RealSense raw depth (`/depth.z16`) is relayed by OLP (`cell_camera.go`), but no planner or execution code consumes it (grep of `weld_planner`, `offline-programming/v1/ui`, `steamdeck` and `mcp`). — [cell-camera/v1/README.md L7](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/cell-camera/v1/README.md#L7); [offline-programming/v1/cell_camera.go](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/offline-programming/v1/cell_camera.go)
- **No external path-offset input.** The Cartesian motion server takes UDP jog intents and refuses pose inputs ("Pose inputs are refused with that reason until an explicit pose schema … exist"). The rt-control API surfaces are observe, session, machine, jog, trajectory and program; none is a superimposed-offset channel. — [motion-server/v1/README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/motion-server/v1/README.md); [rt-core/README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/README.md)
- **Grep results (whole tree, PDFs excluded).**
  - `seam.?track`: 4 hits, all design docs.
  - `laser`: 4 hits (a process-type enum value and a UI option).
  - `touch.?sens`: 1 hit (the deferral above).
  - `arc.?sens|through.?arc`: 2 hits (the "no … arc sensing" line, and an unrelated test name).
  - `arc voltage|arc current|weld current`: 3 hits, all RESERVED/placeholder text.
  - `superimpos|path_offset|external correction|sensor offset|online correct`: no hits.
  - Source: repository grep at `edd2a5a`
- **The only in-cycle sensing is drive-side.** Joint torque and following error feed a "collision watchdog … that faults an axis when torque or following-error bounds are breached. It detects an impact after it happens." The A6-EC PDO carries touch-probe objects (0x60B9–0x60BC) that are not used for weld touch sensing (no consumer found). — [Safety model (docs)](https://advancedmetalresearch.com/docs/get-started/safety-model); [telemetry-presets-and-safety.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/docs/drives/a6ec/telemetry-presets-and-safety.md)
- **Unmerged external contribution (not welding).** Closed PR #1 proposed a "torque-ended closing jog on J7" (a gripper) from 1 ms telemetry, which is torque sensing for gripping. It was withdrawn by its author: "Closing: opening this against the partner-deploy repo instead of the public mirror." — [PR #1](https://github.com/advanced-metal-research/RosieOS-public/pull/1)
- **Marketing claims a paid, closed tracking product.**
  - The welding-automation page: "Holds the torch on the joint within 0.20 mm"; "Adjusts path, torch and heat in real time"; "detects faults from arc sound"; it "monitors the weld pool". It is a "Paid, optional expert skill" that "uses the same open APIs and raw sensor access anyone gets". No measurement method is given for the 0.20 mm figure. — [advancedmetalresearch.com/welding-automation](https://advancedmetalresearch.com/welding-automation)
  - The War Machine page: the "welding intelligence package tracks the seam within 0.20 mm and monitors the weld pool. It is a paid, optional skill"; "Mast-mounted scanners … end-effector sensors … AMR designs and builds this sensing hardware". — [advancedmetalresearch.com/war-machine](https://advancedmetalresearch.com/war-machine)
  - The home page hosts a "Seam tracking demo" video (`/assets/video/seam-tracking.webm`, HTTP 200, video/webm). — [advancedmetalresearch.com](https://advancedmetalresearch.com/)

### Inferences
- The online tracking the company advertises is **open-core by design**. Sensing and correction are a closed, paid add-on that runs on the open APIs. The open APIs currently expose no path-correction input (jog, trajectory and program only), so the paid skill presumably needs either newer private API surface or a different execution path. That is an inference; it was not verifiable.
- For OpenWeld, RosieOS contributes **zero** reusable online-tracking code. It is useful only as an architecture and safety reference.

### Gaps
- The seam-tracking demo video and the lab-floor video were not viewed (only their HTTP headers were checked). Whether they show an arc, which robot or controller ran them, and whether RosieOS was in the loop are unverified.
- Whether the private `advanced-metal-research/RosieOS` repository (HTTP 404 to the public) contains sensing code cannot be checked.

## Q3. Power-source integration, safety design and calibration

### Takeaway
- **Power source:** none. No welder model or protocol is supported. The arc output is refused end to end, and weld parameters are stored data that "nothing sends … to a power source".
- **Safety:** the most rigorous safety *design* among the candidates audited so far. It covers lease expiry in the 1 kHz core, Stop that drops outputs in the same cycle, output expiry, readback checks, fast-input permits, dry-run, a fail-closed verifier, an explicit standards mapping and an honest "no safety-rated function" statement. Process-side interlocks are unqualified on hardware, and the A6-EC drives have no STO (the E-stop acts through a contactor).
- **Calibration:** Home/encoder references; capped per-cell kinematic and limit corrections; and a 4-point table work-frame fit with refusal limits. There is no TCP calibration procedure and no sensor calibration.

### Cited Findings
**Power source**
- The docs capability table: "Weld parameters (wire, gas, arc, travel speed) | Stored as program and preset data. Nothing sends them to a power source." — [Process I/O and sensing (docs)](https://advancedmetalresearch.com/docs/concepts/process-io-and-sensing)
- The design boundary: "Rosie owns path, requested constant TCP weld speed and weld start/stop; power-source process parameters remain on the welder. An unassigned weld command must refuse before execution." — [IO_WELD_IMPLEMENTATION.md L14](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/steamdeck/real/v5/docs/IO_WELD_IMPLEMENTATION.md#L14)
- "Physical welder qualification remains pending. Do not substitute an ordinary output row for a weld start." — [steamdeck/real/v5/README.md L220](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/steamdeck/real/v5/README.md#L220)
- The torch qualification gate:
  - "Cell configurations retain `torch_qualified: false` … The candidate qualified path requires a reviewed `torch_qualification_record`, one torch output with independent wired readback, and a fast permit input."
  - "No terminal exists on either bench."
  - "Physical qualification, real wire timing and weld quality remain untested."
  - Source: [rt-core/docs/CELL_IO.md L130-139, L175-179](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/docs/CELL_IO.md#L130-L179)
- **Discrepancy.** The public mirror's template allows `torch_qualified` "false, or true only with reviewed hardware qualification and its record below". The 2026-12-18 docs say "`false` only. … The compiler accepts no other value." — [rt-core/config/templates/machine.json L341-344](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/config/templates/machine.json#L341-L344); [Process I/O and sensing (docs)](https://advancedmetalresearch.com/docs/concepts/process-io-and-sensing)
- **Welder names occur only as references.** Panasonic appears only as a manual citation for teach-pendant semantics. Fronius, Fanuc ArcTool and KUKA ArcTech appear only in a design comparison ("The parameter decomposition is good and was borrowed deliberately"). No Fronius, Lincoln, Miller, ESAB, Kemppi, Lorch, OTC or WeldCom driver exists. — [weld_planner/v1/docs/DECISIONS.md L52](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/docs/DECISIONS.md#L52); repository grep
- **Weld presets are unverified.** The GMAW preset note reads: "the arc numbers are unverified at 17 until they are welded". — [gmaw-steel-fillet.json](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/data/presets/weld/gmaw-steel-fillet.json)

**Safety**
- The docs: "**RosieOS contains no safety-rated function.** The cell's hardware E-stop and safety chain are the only emergency stop"; "There is no software E-stop". — [Safety model (docs)](https://advancedmetalresearch.com/docs/get-started/safety-model)
- **Standards mapping, written 2026-09-15:**
  - "Our copy of the A6-EC manual documents no STO input or safety rating; the stop chain therefore acts on the drives' supply or a contactor".
  - "Stop fence = category 0 behaviour at the software level; Halt = category 2 behaviour; neither is the safety function".
  - "nothing here is PL-rated".
  - "Fact (2026-09-15): no digital input is wired or declared on any cell".
  - Source: [telemetry-presets-and-safety.md L34-57](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/docs/drives/a6ec/telemetry-presets-and-safety.md#L34-L57)
- **E-stop chain wiring is published:** "E-STOP Pushbutton … Use NC contact (in series with contactor coil)". — [brake-wiring-diagram.mermaid L49](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/docs/drives/a6ec/brake-wiring-diagram.mermaid#L49)
- **Software stops:**
  - Lease expiry: the core "clears the drive controlword when it lapses, so this still works if rt-control itself stops responding" (500 ms on `lan`).
  - Jog input age: at most 250 ms.
  - OLP heartbeat loss: 5 s, raising `ui_heartbeat_lost`.
  - Stop: "Cell I/O outputs go OFF in the same cycle".
  - Source: [Safety model (docs)](https://advancedmetalresearch.com/docs/get-started/safety-model)
- **Process-off conditions (designed).** Outputs go OFF on Stop or a fence, a permit lapse, "a fast input drops", "the I/O exchange is lost", or a readback disagreement after three exchanges. The native output deadline is 200 ms. "Qualified weld expiry or loss of I/O permission faults execution before another motion sample; it cannot silently continue the path with its weld output lost." These remain "Not qualified on hardware". — [Process I/O and sensing (docs)](https://advancedmetalresearch.com/docs/concepts/process-io-and-sensing); [CELL_IO.md L177](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/docs/CELL_IO.md#L177); [IO_WELD_IMPLEMENTATION.md L127](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/steamdeck/real/v5/docs/IO_WELD_IMPLEMENTATION.md#L127)
- **Dry run:** "Dry-run behavior must be explicit, with no physical process output"; "Trace and dry-run strip these process actions". OLP offers the run mode "Dry run · process outputs off". — [IO_WELD_IMPLEMENTATION.md L46](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/steamdeck/real/v5/docs/IO_WELD_IMPLEMENTATION.md#L46); [Safety model (docs)](https://advancedmetalresearch.com/docs/get-started/safety-model)
- **Hardware lessons are recorded in the repository:**
  - "switching an output wired to the E-stop once took a cell's EtherCAT link down and invalidated Home on every axis". — [IO_WELD_IMPLEMENTATION.md L56](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/steamdeck/real/v5/docs/IO_WELD_IMPLEMENTATION.md#L56)
  - "a decode there stalled EtherCAT and invalidated Home". — [README.md L300](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md#L300)
- **Unverified motion paths.** "Jog, moves and Home are not verified" by the collision verifier; they rely on the motion start gate. The collision watchdog "can compile without it" (the compiler warns `missing-collision-watchdog`). — [Safety model (docs)](https://advancedmetalresearch.com/docs/get-started/safety-model); [rt-core/README.md L120](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/README.md#L120)

**Calibration**
- **Table work-frame calibration.**
  - Method: "the operator steers the torch TCP to the four true corners of positioner table A's top … a RIGID BASE/WORK-FRAME CORRECTION … NOT per-joint/link-parameter calibration".
  - Refusal rule: "A fit whose correction exceeds 50 mm or 5 deg is REFUSED".
  - Status: the public record is `"source":"identity_uncalibrated","point_count":0`.
  - Sources: [robot_v4_table_calibration.hpp L4-41](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/motion-server/v1/src/robot_v4_table_calibration.hpp#L4-L41); [rosie_1400_v3/provenance/calibration.json](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/robot_description/robots/rosie_1400_v3/provenance/calibration.json)
- **Per-cell `machine_planning_calibration.json`.** It can narrow limits and apply "a small kinematic correction to a joint origin … capped by the description's `kinematic_correction_caps`". It "is per cell and is not stored in the repository". Plans are bound to its SHA-256. — [Robot description and coordinate frames (docs)](https://advancedmetalresearch.com/docs/concepts/robot-description-and-frames)
- **TCP and sensors.** The torch TCP is a preset/geometry value (`tcp_offset_mm`, defaulting to `[0,0,0]` in the legacy CAD extractor). The repository has no TCP-calibration routine and no camera or hand-eye calibration (grep). — [cadquery/v1/python/extract_weld_edges.py L26](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/cadquery/v1/python/extract_weld_edges.py#L26)

### Inferences
- The safety architecture (core-level lease watchdog, output expiry, readback, fast permits, explicit dry-run, fail-closed verification) is the pattern OpenWeld's sequencer and supervisor should copy. It is better specified than anything in the RPI, hold_and_weld or WeldForge code.
- For a welding deployment, the missing pieces are the welder handshake (arc-established input, schedule/job select), torch-output hardware qualification, and a TCP calibration procedure.

### Gaps
- Whether any installed AMR cell has a qualified torch output in its private configuration is unknown. The public templates and docs say none does.

## Q4. Hardware target, third-party arms, published BOM and GPU

### Takeaway
RosieOS targets AMR's own Rosie arms built from **STEPPERONLINE A6-EC EtherCAT servos** (commodity CiA-402 drives with 17-bit absolute encoders), on PREEMPT_RT with an IgH master, a RevPi for I/O and a Jetson or PC for planning. The drive layer is generic CiA-402 and is configured by JSON, so other CiA-402 EtherCAT servos *could* be described. In practice A6-EC is the only real drive profile shipped. There is no support for controller-based arms (UR, ABB, Fanuc) and none for open-loop steppers (PAROL6-class). A partial BOM (motors and gearboxes per joint) and wiring diagrams are published; the arm CAD is not. CAD-to-weld planning needs an NVIDIA GPU with CUDA ≥ 12, or a Jetson Thor.

### Cited Findings
- **Robot models:** `rosie_1400_v3`, `rosie_1420_v1`, `rosie_1430_v1`, `bench_one_motor_1to1`, `bench_nine_motors_1to1` and `linear_rail_1axis`. — [README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md); [robot_description/robots](https://github.com/advanced-metal-research/RosieOS-public/tree/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/robot_description/robots)
- **Drive profiles:** `a6ec.json`, `a6ec_1b02.json`, `a6ec_bench_1to1*.json`, `cia402_sim*.json`, `dio_terminal.json`, `planet_iecs_1116_do.json`, `revpi_dio.json`, plus `motors/stepperonline-a6.json`. "`templates/drive.json` describes CiA402 drive fields". — [rt-core/config](https://github.com/advanced-metal-research/RosieOS-public/tree/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/config); [rt-core/config/README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/config/README.md)
- **Partial Rosie 1400 BOM:**
  - Motors: J1–J3 A6M80-1000H2B1-M17 with HSS-40-100 (100:1); J4 A6M60-400H2B1-M17 with HRP130KK-G18 (18:1); J5 a 27:2 belt stage; J6 HRP85 (10:1).
  - Encoder model: "17-bit motor-side absolute count model".
  - Axes: the 1400 has nine mapped axes (J7–J9 positioner).
  - Sources: [rt-core/docs/robots/rosie_1400/README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/docs/robots/rosie_1400/README.md); [component-list.json](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/docs/robots/rosie_1400/component-list.json); [wiring-diagram.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/docs/drives/a6ec/wiring-diagram.md)
- **CAD.** The leak check "refuses CAD source files (STEP, IGES and the like) … the bundled Dog Box STEP and the shared pedestal mesh are the reviewed exceptions". The only STEP file in the tree is `cadquery/v1/step/dog_box.step`, a workpiece. — [tools/public-mirror/README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/tools/public-mirror/README.md)
- **Simulation kits.** The product page offers "free STEP, URDF, MuJoCo, and GLB simulation kits", with no licence stated. The `advanced-metal-research/rosie-sim-kits` repository has no licence (API `license: null`). — [advancedmetalresearch.com/rosie](https://advancedmetalresearch.com/rosie); `gh api orgs/advanced-metal-research/repos`
- **New axes need no code.** `linear_rail_1axis` "needs no code changes: the rail is described as configuration only". Its status line, however, says "Nothing has run on hardware yet." — [linear_rail_1axis/README.md L4-12](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/robot_description/robots/linear_rail_1axis/README.md#L4-L12)
- **Third-party arms.** The only non-Rosie robot model is a `ur10_demo.py` Tesseract demo with a mesh-less UR10 URDF. It has no UR, ABB, Fanuc, KUKA or Yaskawa driver (grep). — [tesseract/v1/python/ur10_demo.py](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/tesseract/v1/python/ur10_demo.py)
- **Host requirements.** Live admission needs "PREEMPT_RT, locked memory, CPU/FIFO admission and a matching IgH kernel master". The RevPi (`revpi-debian12`) servo host was "first used … 2026-11-13". — [rt-core/README.md L287](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/README.md#L287)
- **Vendor hardware pricing and status:**
  - Rosie 1400: "$29,000 per robot, with a fully refundable $500 deposit … Deliveries begin Q1 2027"; "6 axes, 1,400 mm … payload 15 kg … ±0.05 mm". — [advancedmetalresearch.com/rosie](https://advancedmetalresearch.com/rosie)
  - War Machine cell: pre-order, "$250,000 launch price" for orders before 31 Dec 2026, no delivery date. — [advancedmetalresearch.com/war-machine](https://advancedmetalresearch.com/war-machine)
- **Model-list mismatch.** The website lists Rosie 600, 1000 and 1400. The repository has 1400 v3, 1420 v1 and 1430 v1, and the docs name "the Rosie 1400 and Rosie 1420". — [advancedmetalresearch.com/rosie](https://advancedmetalresearch.com/rosie); [docs llms.txt](https://advancedmetalresearch.com/docs/llms.txt)

### Inferences
- **PAROL6-class steppers.** These cannot be driven: rt-core requires CiA-402 CSP drives with absolute-encoder feedback, Home evidence and following-error supervision. A PAROL6 would need an EtherCAT closed-loop retrofit (for example, A6-EC servos), or a new back end replacing `rosie-rt-core`.
- **UR, ABB, Fanuc.** RosieOS would have to be cut above `rt-control`: OLP plus the weld planner emitting `.rdt` joint trajectories to a new vendor bridge. The weld planner and OLP depend on the robot-description contract (URDF + `config.json` + `spheres.json`), so a third-party URDF is feasible in principle. No such bridge exists.
- **Hardware cost.** A6-EC drives are commodity parts, so a DIY arm on RosieOS is plausible. It still needs an EtherCAT/PREEMPT_RT host plus a CUDA GPU for CAD planning.

### Gaps
- A6-EC drive and motor prices were not collected.
- Whether any non-AMR arm has run RosieOS is unknown. PR #1's "partner-deploy repo" and robot "r0004" with a J7 gripper suggest that a partner (GitHub org `tuurnyrobotics`, created 2026-03-11) runs it, but for gripping, not welding. — [PR #1](https://github.com/advanced-metal-research/RosieOS-public/pull/1)

## Q5. HMI, docs and install; tests and CI; releases; contributors, history and responsiveness

### Takeaway
- **HMI, docs and test volume** are far beyond every other candidate:
  - a browser OLP, a Steam Deck pendant, the `rosie` CLI and an MCP server;
  - a 53-page docs site with install, quickstart and API references;
  - about 1,871 Go, 741 Python and 1,217 TypeScript test functions, plus C++ tests;
  - 12 CI workflow files.
- **Public repository health** is that of a **one-off mirror drop**:
  - 2 commits (2026-11-20 and 2026-11-22), no update since;
  - no tags or releases;
  - Actions disabled (0 runs);
  - 2 company contributors;
  - a policy that "No pull request is merged on the mirror, by anyone";
  - the one live external PR has been unanswered for 5 days.

### Cited Findings
- **Repository metadata:**
  - Created 2026-11-02, last push 2026-11-22, Apache-2.0.
  - 1 star, 3 forks (DBassRobotics, kvnloo, tuurnyrobotics), 1 branch, 0 releases, 0 tags.
  - Contributors: `demelere` 1 and `terrorproforma` 1.
  - Commits: `aedcd09` 2026-11-20 "RosieOS: first public release" and `edd2a5a` 2026-11-22 "RosieOS: add the Rosie 1430 model and an example 1430 cell".
  - Source: `gh api` on [RosieOS-public](https://github.com/advanced-metal-research/RosieOS-public), 2026-12-21
- **PRs:**
  - #1, by `alextuurny`, opened and closed 2026-12-14 within 5 minutes and not merged. The author's comment: "opening this against the partner-deploy repo instead of the public mirror".
  - #2, by `kvnloo`, opened 2026-12-16: a URDF `ChainJoints` infinite-loop fix with tests. Still open with 0 comments on 2026-12-21.
  - No issues have been filed.
  - Sources: [PR #1](https://github.com/advanced-metal-research/RosieOS-public/pull/1); [PR #2](https://github.com/advanced-metal-research/RosieOS-public/pull/2)
- **Mirror policy:**
  - "The mirror's history is one commit per publish; nothing from this repository's history reaches it."
  - "No pull request is merged on the mirror, by anyone … a commit merged on the mirror would be dropped by the next publish … Actions is disabled on the mirror".
  - Accepted PRs are applied privately "with its author kept".
  - Source: [tools/public-mirror/README.md L52-57](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/tools/public-mirror/README.md#L52-L57)
  - `gh api …/actions/runs` returns `total_count: 0`.
- **The mirror lags the private repository.** The docs (updated 2026-12-18) cite files that are absent from the mirror, for example `steamdeck/virtual/bridge/*.go` and `steamdeck/virtual/v1`. The README lists `coordination/v1` ("Fleet Board: Cloudflare Worker + D1"), which is also absent. — [Architecture (docs)](https://advancedmetalresearch.com/docs/concepts/architecture); [README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md)
- **CI workflows** in `.github/workflows`: `rt-core.yml` ("native tests, sanitizer run, IgH live build"), `rt-core-consumers.yml`, `weld-planner-verifier.yml`, `weld-preflight-adapter.yml`, `quality-pilot.yml`, `pr-admission.yml` (shadow mode), `deployment-surface.yml`, `ci-gate*.yml`, `leak-check.yml`, `mcp-server.yml` and `triage-labels.yml`. The README adds: "No workflow builds or tests `steamdeck/real/v5` yet. Linters and CI do not prove installation, controller admission or physical execution." — [README.md L324](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md#L324); [.github/workflows](https://github.com/advanced-metal-research/RosieOS-public/tree/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/.github/workflows)
- **Test volume** (grep counts at `edd2a5a`): 918 test files; 1,871 `func Test…` (Go); 741 `def test_` (Python); 1,217 `test(`/`it(` (TypeScript). The weld planner has 69 test files. The pixi tasks include `test`, `motion-test` and `lint` (ruff). — repository grep; [weld_planner/v1/pixi.toml](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/pixi.toml)
- **Versioning:** `rt-core-v0.1.0` release tag (in the spec), weld planner `version = "0.1.0"`, MCP server 0.1.0, and content-addressed configuration digests (`configuration_sha256`). The `v0.1.0` release spec that the README references is not in the mirror (only `releases/robot-stack/next/`). — [releases/robot-stack/next/rosie-rt-core.json](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/releases/robot-stack/next/rosie-rt-core.json)
- **Hard-coding.** "The real cells' and benches' configs are site configuration kept in the private repository." The public example cells use "RFC 5737 documentation addresses and the login is 'changeme' … activate is false". — [rt-core/README.md L150](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/README.md#L150); [rt-core/config/cells/example-arm-1430.json](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/config/cells/example-arm-1430.json)
- **Docs site.** Its 53 pages cover installation, quickstart, safety model, architecture, the weld-planning concepts, the "Process I/O and sensing: current status" page, guides ("Program a weld from CAD", "Connect to a cell and run a program", "Install rt-core on a cell host", "Add a robot model") and OpenAPI specs. — [docs llms.txt](https://advancedmetalresearch.com/docs/llms.txt)
- **Self-declared maturity.** "Production source | rt-core …, both motion servers, OLP dense execution and the local simulator, the weld planner, robot descriptions". "Current, not qualified | Pendant v5 … MCP server 0.1.0 (robot actions and jogs tested against fakes only)". — [Architecture § Maturity (docs)](https://advancedmetalresearch.com/docs/concepts/architecture#maturity)
- **History before the mirror.** The predecessor `advanced-metal-research/GradientOS` (MIT, created 2025-06-22, default-branch commits to 2026-02-18, 24 stars) describes a "robot control and offline programming stack for Gradient Robotics arms". Dated entries in the RosieOS docs run from 2026-02 to 2026-11, densest Aug–Nov 2026 (grep histogram). — `gh api repos/advanced-metal-research/GradientOS`; repository grep

### Inferences
- The engineering process (qualification plans, shadow-mode PR admission, leak checks, digests, an explicit "unverified" vocabulary) is industrial-grade. Outsiders cannot observe CI results, release artefacts or responsiveness, though, so the public project behaves like a periodic code drop.

### Gaps
- Private-repository activity and contributor count are not observable. The YC page lists a team size of 3. — [YC](https://www.ycombinator.com/companies/advanced-metal-research)

## Q6. Evidence of real welds or customer deployments

### Takeaway
The repository has solid evidence that **real Rosie arms move under RosieOS**: deploy timings measured on a Rosie 1430 cell, "arms in service", and hardware incidents. It has **no evidence of a weld made by this code**, and the code itself cannot switch an arc. The company's website *claims* lab welding, seam tracking within 0.20 mm and metallurgical testing, without data. Both products are on pre-order, with arm deliveries starting Q1 2027. No customers are named anywhere.

### Cited Findings
- **Real robot motion (verified in the repository):**
  - The deploy table header reads "Duration (a Rosie 1430 cell)": "Configuration-only … 35.5–36.9 s per apply"; one full release "took 24m44s". — [README.md L251](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md#L251)
  - "the values the 1430 arms in service run". — [rt-core/config/cells/README.md L52](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/config/cells/README.md#L52)
  - "The LA Rosie 1420 bench reported all six Home references invalid". — [home-load-recovery-2026-09-23.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/offline-programming/v1/docs/home-load-recovery-2026-09-23.md)
- **No real welds (verified in the repository):**
  - "Physical qualification, real wire timing and weld quality remain untested." — [CELL_IO.md L179](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/docs/CELL_IO.md#L179)
  - "Physical welder qualification remains pending." — [steamdeck/real/v5/README.md L220](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/steamdeck/real/v5/README.md#L220)
  - "Nothing checks bead quality, arc behaviour or process parameters. Torch outputs are refused everywhere, so no program can switch a torch on." — [Weld planning, verification and evidence (docs)](https://advancedmetalresearch.com/docs/concepts/weld-planning-and-verification)
  - Issue 0008's "three real placed projects" (bracket_a_2x, bracket_b_2x, hitch_2x; 52 seams) are CAD corpora for the planner (`data/motion/oracles/seams.*.json`), not welded parts. — [issue 0008](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/docs/issues/0008-a-curved-weld-line-cannot-be-tracking-certified.md); [weld_planner/v1/data/motion/oracles](https://github.com/advanced-metal-research/RosieOS-public/tree/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/data/motion/oracles)
- **Company marketing (unverified claims):**
  - The home page: Rosie 1400 "on the test floor of the Hawthorne R&D lab" (video); a "Seam tracking demo" video. — [advancedmetalresearch.com](https://advancedmetalresearch.com/)
  - The metallurgy page: "Welds from every procedure we develop are sectioned and inspected here", citing ISO 13919-1, ASTM E165 and ISO 15614-11. It names no samples, dates or results, and claims no accreditation. — [advancedmetalresearch.com/metallurgy](https://advancedmetalresearch.com/metallurgy)
  - The War Machine page: "processes are proven in AMR's Hawthorne R&D lab before shipping"; no customers or production results. — [advancedmetalresearch.com/war-machine](https://advancedmetalresearch.com/war-machine)
- **YC profile:**
  - Spring 2026, Los Angeles, founded 2025, team size 3, tagline "Machine intelligence for American Welding".
  - "We are building American-made robotic welding cells that combine computer vision …".
  - It names no customers, deployments or weld counts.
  - Source: [YC company page](https://www.ycombinator.com/companies/advanced-metal-research)
- **Secondary aggregators** add nothing verifiable; one calls itself a reconstruction, and another says "No revenue metrics, no named customers, no beta evidence". — [Round Funded](https://www.roundfunded.com/en/yc-startup/advanced-metal-research); [YC Tier List](https://yctierlist.com/s26/advanced-metal-research/)
- **Public code on the website.** The site links "RosieOS on GitHub" to `advanced-metal-research/RosieOS`, which returns HTTP 404 publicly, i.e. it is private. — [advancedmetalresearch.com/rosie](https://advancedmetalresearch.com/rosie); `gh api repos/advanced-metal-research/RosieOS` → 404

### Inferences
- Any welds the company has made (if the videos show real arcs) would have been made with private code and/or the paid skill, not with this repository as published. The public code refuses torch outputs.
- "Installed cells" means AMR's own lab and bench cells (LA 1420 bench, Rosie 1430 cells) plus possibly one gripping partner. Customer welding deployments are not evidenced, which is consistent with arm deliveries "begin[ning] Q1 2027".

### Gaps
- The videos were not viewed, so whether they show arc-on welding, and on which software, is unverified.
- The company's LinkedIn and X accounts (`x.com/amrwelding`) were not read.

## Q7. Licence, third-party components and excluded or private parts

### Takeaway
All first-party code in the mirror is **Apache-2.0** (LICENSE, NOTICE, THIRD_PARTY_NOTICES). The commercially important welding capabilities are **outside** the open code:
- the paid "welding intelligence" skill: seam tracking, pool monitoring, arc-sound detection;
- the private "Weld Preflight" package;
- real cell, bench and calibration configurations;
- the robot CAD;
- the private-repository history and records.

### Cited Findings
- **Licence files.** `LICENSE` is the Apache License 2.0 text (202 lines). The NOTICE reads: "Copyright 2025-2026 Gradient Industrial Robotics Corporation, doing business as Advanced Metal Research." — [LICENSE](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/LICENSE); [NOTICE](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/NOTICE)
- **Third-party material:**
  - STEPPERONLINE A6-EC manual PDFs and the ESI XML "are not covered by the Apache License". The PDFs listed are not present in the mirror; the ESI XML is.
  - An IgH EtherCAT start script (GPL-2.0) is embedded as a test fixture.
  - libethercat (LGPL-2.1) is downloaded and linked dynamically.
  - Source: [THIRD_PARTY_NOTICES.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/THIRD_PARTY_NOTICES.md)
- **Private paths.** `private-paths.txt` covers "the team devlog and agent scratchpads, the rt-core tracker and raw bench records, a skill whose license forbids redistribution". The file itself is excluded from the mirror. — [tools/public-mirror/README.md L10](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/tools/public-mirror/README.md#L10)
- **Private Weld Preflight.** "RosieOS … does not import or vendor Weld Preflight"; "Current release assets live in the same private RosieOS repository". A missing package yields `capability_unavailable` and "does not change the planner result". — [WELD_PREFLIGHT_PACKAGE.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/weld_planner/v1/docs/WELD_PREFLIGHT_PACKAGE.md)
- **Paid skill.** The welding skill is a "Paid, optional expert skill"; "skills are 'licensed one by one'". — [welding-automation](https://advancedmetalresearch.com/welding-automation); [advancedmetalresearch.com](https://advancedmetalresearch.com/)
- **Private evidence.** Bench acceptance evidence is cited as "(evidence: the bench record of that day, private)". — [telemetry-presets-and-safety.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/rt-core/docs/drives/a6ec/telemetry-presets-and-safety.md)
- **Removed history.** "The earlier bring-up trees (`robot/v1`–`v10`, `daemon/v2`, `urdf/v2`–`v5`, the `steamdeck/real/v1`–`v3` Deck demos) and the Fusion-to-URDF tooling were removed before the open-source release." — [README.md](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/README.md)

### Inferences
- The licence is clean for reuse of the controller, OLP, planner and safety patterns. Welding-process and online-tracking capability are a commercial, closed layer: classic open-core.

### Gaps
- No check was made of whether pixi/npm/Go dependencies include copyleft or CUDA-licensed components (for example NVIDIA Warp's licence) that would affect redistribution of a built planner.

## Q8. Rubric score (same rule as deployment_readiness_audit.md)

### Takeaway
**RosieOS-public scores 11/22 overall**, tying the RPI WAAM stack for the top total. It scores **2/10 on the capability subset**, near the bottom: below RPI (7), final_st (5) and OpenWeld/WeldForge/ROSWELD/le_classmate (3); equal to abb-welding-vision (2); above hold_and_weld and vomolexandr (1). It is the strongest *software platform* audited, but it is not a welding system yet: it has no arc, no welder interface and no sensing.

### Cited Findings

| Criterion | Score | Evidence (see Q1–Q7 for links) |
|---|---|---|
| Real welds | **0** | The public code refuses torch outputs. The repository says "weld quality remain[s] untested" and "Physical welder qualification remains pending". The company's lab-weld claims carry no data and are not attributable to this code. |
| Offline | **1** | Complete STEP → joint detection → torch-angle search → GPU trajectory optimisation with collision, limit and tracking certificates → `.rdt` export → load/play on real Rosie cells (motion). It is not proven by a real robot *weld* (dry run only). Weave is not executed. |
| Online | **0** | "No laser, vision, touch or through-arc sensing, and no runtime path correction." |
| Power source | **0** | No welder protocol, schedule selection or arc-established feedback. The torch output is refused at every layer, and weld parameters are "Stored … Nothing sends them to a power source". Scored like abb-welding-vision (weld I/O blocked by design). |
| Safety | **1** | The best design audited: core lease watchdog, Stop → outputs OFF in the same cycle, output expiry, readback, fast permits, dry-run, a fail-closed verifier, a published E-stop/contactor wiring diagram and a standards analysis. Process interlocks are "Not qualified on hardware", the drives have no STO, there is no safety-rated function, and arc-off has never been exercised with a real arc. |
| Calibration | **1** | Home/encoder anchors, a capped per-cell kinematic correction, and a 4-point table work-frame fit with refusal limits. No TCP calibration routine and no sensor calibration. The public record is `identity_uncalibrated`. |
| Usability | **2** | Browser OLP, Steam Deck pendant, `rosie` CLI and MCP. A 53-page docs site with install and quickstart. New axes and cells by JSON configuration ("needs no code changes"). |
| Engineering | **2** | About 3,800 test functions across Go, Python and TS plus C++ tests; 12 CI workflows; versioned components and release specs; content-addressed configs; no site hard-coding (real cells private, RFC 5737 placeholders). Caveats: no public tags or releases, and Actions disabled on the mirror. |
| Maintenance | **1** | The public mirror is a one-off drop: 2 commits, 2026-11-20 and 2026-11-22. Two company contributors. A no-merge policy; PR #2 unanswered after 5 days. Private activity is evident from docs updated 2026-12-18, but it is not observable. |
| Licence | **2** | Apache-2.0 LICENSE, NOTICE and THIRD_PARTY_NOTICES for all first-party code. The proprietary parts (paid skill, Weld Preflight) are outside the repository. |
| Portability | **1** | Portable core (CiA-402 drive templates, robot-description contract, config-only new axes) but a single real back end (A6-EC EtherCAT on PREEMPT_RT/IgH), a CUDA GPU for CAD planning, and no UR/ABB/Fanuc or stepper support. |
| **Total** | **11/22** | |
| **Subset {welds, offline, online, power, safety}** | **2/10** | |

Sensitivity (judgement calls; the subset leader, RPI at 7/10, does not change under any of them):
- Credit the company's lab welds or videos to a "related version of the code": real welds 1, giving **12/22 and 3/10**.
- Treat the designed, readback-checked torch output and weld start/stop boundaries as a partial power-source interface: power 1, giving **+1 total and +1 subset**.
- Count private-repository activity (docs updated 2026-12-18): maintenance 2, giving **+1 total**.
- Count A6-EC commodity drives as "cheap, available hardware": portability 2, giving **+1 total**.
- Require public releases or tags for engineering 2: engineering 1, giving **−1 total**.
- Plausible range: **10–15/22 and 2–4/10**.

Comparison with the existing scorecard: RPI WAAM 11/22 (7/10); OpenWeld 10 (3); hold_and_weld 9 (1); WeldForge 9 (3); ROSWELD 8 (3); abb-welding-vision 8 (2); le_classmate 6 (3); final_st 5 (5); vomolexandr 4 (1). — [deployment_readiness_audit.md](deployment_readiness_audit.md)

### Inferences
- RosieOS confirms the audit's earlier conclusion: the overall total rewards packaging and licence, while the subset tracks deployability. RosieOS maximises the former and scores 2/10 on the latter.
- For OpenWeld, three things are worth adopting as patterns (all Apache-2.0):
  - the safety and I/O semantics: output expiry, readback, fast permits, the torch-qualification gate, explicit dry-run;
  - the lease and fence control admission;
  - the "certify before execution" plan contract.
- Nothing in RosieOS helps with online seam tracking, the welder handshake or PAROL6 stepper control. Those remain OpenWeld's own work, or would require buying a vendor tracker or AMR's paid skill.
- RosieOS changes the answer to "closest deployment-ready project with offline and online tracking" only on the offline/controller side. It is not deployment-ready for welding by its vendor's own statement: "RosieOS moves the robot. It does not yet run the welding process."

### Gaps
- Scores rest on the public mirror at `edd2a5a` (2026-11-22) and the docs as of 2026-12-18. The private repository may already contain more (for example, a qualified torch path); the public mirror and docs say it does not.

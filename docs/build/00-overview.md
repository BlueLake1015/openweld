# 00 — System overview for builders

This page tells you **what you are building, where every piece sits, and in which order to
build it**. The other build documents go deeper:

| Doc | Content |
|---|---|
| [01-bom.md](01-bom.md) | everything to buy or make, with estimated cost |
| [02-assembly.md](02-assembly.md) | step-by-step assembly with a checkpoint after each stage |
| [03-commissioning.md](03-commissioning.md) | from an assembled cell to a calibrated cell |
| [04-validation.md](04-validation.md) | safety validation and the dry-run acceptance (go/no-go gate) |
| [05-live-welding-handover.md](05-live-welding-handover.md) | for the qualified welding operator, after the gate |
| [06-safety.md](06-safety.md) | hazard analysis and the safety architecture |

> **Status.** The design is complete and verified in simulation and calculation. No OpenWeld
> cell has been built yet. Physical results go in
> [../results/physical_results.md](../results/physical_results.md), simulated results are in
> [../results/simulated_results.md](../results/simulated_results.md). Dry run first: live
> welding only by a qualified welding operator, after the safety validation.

## 1. What the cell does

OpenWeld OW-JOB-001 is the reference task. The cell welds a **100 mm autogenous lift-arc TIG
square butt joint** between two 100 × 50 × 1.0 mm AISI 304 coupons. The joint has zero gap
and sits on a grooved copper backing bar. The arc starts and stops 3 mm inside the coupon
ends, so the seam is 94 mm long. The weld procedure OW-WPS-001 is 45 A, 1.5 mm arc length,
3.0 mm/s travel and 10° push. That gives about 10.85 V, 488 W and ≈ 98 J/mm.

A cycle runs in this order: approach, touch the seam end, touch the seam start (staying in
contact), lift-arc start, 94 mm travel, crater fill, post-flow hold, retract, park. That takes
about 60 s.

## 2. Block diagram

```mermaid
flowchart LR
    subgraph PC["PC (Linux)"]
        SEQ["openweld sequencer<br/>openweld/sequencer.py"]
        API["PAROL6 Python API<br/>parol6-server (GPL-3.0)"]
        SEQ -- "Parol6Backend<br/>openweld/io/parol6_backend.py" --> API
    end
    subgraph ARM["PAROL6 arm"]
        CB["control board<br/>STM32F446 + 6 x TMC5160"]
        J["6 NEMA17 joints"]
        CB --> J
    end
    API -- "USB, 100 Hz" --> CB
    subgraph WIS["Weld I/O Supervisor (RP2040)<br/>firmware/weld_supervisor"]
        K1["K1 weld trigger<br/>force-guided"]
        K2["K2 touch sense<br/>force-guided"]
    end
    SEQ -- "USB serial, PROTOCOL.md<br/>openweld/io/supervisor.py" --> WIS
    SR["safety relay<br/>E-stop + door"] -- "24V_SAFE (K1 coil only)" --> K1
    SR -- "NC contact in series" --> CB
    KEY["key DRY/LIVE"] --> K1
    K1 -- "dry contact, remote 2T" --> W["DC TIG inverter<br/>lift-arc, DCEN"]
    K2 -- "S+ WORK / S- TORCH" --> TOR
    W -- "torch lead (-)" --> TOR["machine torch<br/>on side-mount holder TH-01..06"]
    W -- "work lead (+)" --> FX["fixture ground stud FX-10"]
    H["Hall sensor on work lead"] --> WIS
    WIS -- "PhotoMOS TOUCH / ARC_OK" --> CB
```

Two layers of protection run independently of each other.

**Hardware layer.** The E-stop, the door switch and the key switch cut the K1 coil supply
directly, and K1 and K2 are interlocked through their NC contacts. The arc is therefore
physically impossible in DRY, during an E-stop, or while the sense relay is closed.

**Firmware and software layer.** The WIS checks the trigger rules, the heartbeat (300 ms),
and arc start and arc loss. The sequencer checks every interlock each 10 ms tick.

The arm's own stop is software-only, through the PAROL6 E-stop input. No safety level (PL or
SIL) is claimed; see [06-safety.md](06-safety.md).

## 3. Cell layout, with numbers

All positions are in the PAROL6 base frame **B**: origin on the J1 axis at the robot mounting
surface, X forward, Z up. Sources are `cad/params.json` and `cad/cell_layout.json`.

```
 top view (not to scale)                                        X_B ->
 y_B
  ^          +------------------------------------------------------------+  CL-01 cell base plate
  |          |                                                            |  860 x 400 x 15 mm, 6061
  |          |   PAROL6        pivot FX-07          boom post CL-02       |  x_B -200 ... 660
  |  +200 ...|   base          (0.318,-0.118)  [fixture]   (0.600, 0)      |  y_B -200 ... 200
  |          |   (0,0)              o          seam centre      #          |
  |          |    [R]      ---------+---------- (0.320, 0) ------#--       |
  |  -200 ...|                    datum pads both ends (FX-06)             |
             +------------------------------------------------------------+
```

| Item | Value | Where it comes from |
|---|---|---|
| Seam centre (work-frame origin W) | B **(0.320, 0, 0.120) m** | layout study `tools/layout_study.py` → `cad/cell_layout.json` |
| Seam direction | along **Y_B** (left to right, seen from the robot), torch spin 90° | layout study: a radial seam gets ≤ 17° joint margin, a left-right seam 45.9° |
| Coupon top surface | **z_B = 120 mm** (riser legs FX-02, 94 mm) | `cad/params.json → fixture.coupon_top_z_base_mm` |
| Pivot dimple apex (FX-07) | W (−118, 2, 0) mm = B (0.318, −0.118, 0.120) m | `params.json → pivot` |
| Datum pads (FX-06) | beyond both seam ends; side faces 187 mm apart | `params.json → fixture.datum` |
| Cable-boom post | B (0.600, 0), **0.60 m from J1**, outside the 0.545 m tool reach | `params.json → cell` |
| Balancer hook | B (0.320, 0.000, 0.811) m | `params.json → cell` |
| Cell base plate | **860 × 400 × 15 mm**, 6061 cast tooling plate | CL-01 |
| Worst joint-limit margin over the whole program | 45.9° (safe limits) | `openweld plan programs/butt_joint_100mm.yaml` |
| Highest joint load during the weld | J3 at 74.8 % of its speed-derated limit | same command |
| Wrist (J5) distance from the arc plume axis | 100 mm | same command |

The drawings are `cad/out/svg/cell_top.svg`, `cell_front.svg` and `cell_side.svg`, and the 3-D
model is `cad/out/step/ASSY_cell_B.step`.

## 4. Subsystems

| Subsystem | Parts / files | Made or bought | Documentation |
|---|---|---|---|
| **Robot** | PAROL6 (official BOM, STL, building instructions) | bought as a kit or built from the official BOM | PAROL6 repo `bfa5555`, PAROL-docs; [01-bom.md §A](01-bom.md) |
| **Torch holder** (frame F) | TH-01 official pneumatic holder (unmodified), TH-02 corner adapter, TH-03 G10 insulator, TH-04 bracket with split clamp ring, TH-05 heat/UV shield, TH-07 stickout gauge, TH-F1…F6 screws | printed, machined, laser-cut | `cad/README.md` §4–5, `cad/out/step/ASSY_torch_holder_F.step` |
| **Torch** | TH-06 straight machine torch (Ø15.9 mm barrel), #6 gas-lens cup, tungsten | bought | [01-bom.md §B](01-bom.md) |
| **Fixture** (frame W) | FX-01 base, FX-02 riser legs, FX-03 grooved copper bar, FX-04 side supports, FX-05 clamp bars, FX-06 datum frame, FX-07 pivot pin, FX-08 centring blade, FX-09 end stops, FX-10 ground stud, FX-11 coupons, FX-F1…F5 | machined; FX-06 ground | `cad/README.md` §6, `ASSY_fixture_W.step` |
| **Cell** (frame B) | CL-01 base plate, CL-02/03 boom post and arm (30×30 profile), CL-04 post foot, CL-05 corner bracket, CL-06 eye bolt + spring balancer, CL-07 PE stud | machined and bought | `cad/README.md` §7 |
| **Weld I/O Supervisor** | RP2040 board, K1/K2 force-guided relays, touch-sense circuit, Hall input, field I/O | built on perfboard or PCB | `electrical/README.md`, `electrical/pinout.md`, `electrical/schematics/*.svg` |
| **Safety chain** | E-stop (2 NC), safety relay, key switch, door switch (option), stack light, welder mains contactor (option) | bought | `electrical/README.md` §4, `schematics/safety_chain.svg` |
| **Welder and gas** | DC TIG inverter (lift-arc, remote 2T), argon, flowmeter | bought | [01-bom.md §B](01-bom.md), [05-live-welding-handover.md](05-live-welding-handover.md) |
| **Software** | `openweld` package (planner, sequencer, calibration, simulator), PAROL6 Python API, WIS firmware | this repo + PAROL6 API | [../learn/08-software.md](../learn/08-software.md) |

The electrical drawings are in `electrical/schematics/`: `wis_block_diagram.svg`,
`wis_pinout.svg`, `safety_chain.svg`, `relay_interlock.svg`, `touch_sense.svg`,
`hall_current.svg`, `io_cells.svg` and `grounding.svg`.

The code modules a builder touches:

| Module | Used for |
|---|---|
| `openweld/cli.py` (`openweld plan / simulate / calibrate / run / gcode`) | every step from planning to the live weld |
| `openweld/models/parol6.py` | joint limits (intersection of model, API and docs), drive data, robot↔model angle offsets |
| `openweld/tool.py` | the torch tool (TCP, mass 0.382 kg, COM) |
| `openweld/calibration/` | pivot TCP, touch latency, 3-2-1 work frame with the electrode-flank correction |
| `openweld/io/parol6_backend.py`, `openweld/io/supervisor.py` | the hardware adapters |
| `programs/butt_joint_100mm.yaml` | the reference job OW-JOB-001 |

## 5. Build order

Each stage ends with a checkpoint (see [02-assembly.md](02-assembly.md)). Never connect the
welder's mains before stage 7.

```mermaid
flowchart TD
    S0["0. Simulation first<br/>pytest; openweld plan / simulate<br/>(no hardware)"] --> S1
    S1["1. Order parts<br/>01-bom.md; long lead: machined FX-06, CL-01"] --> S2
    S2["2. Build PAROL6<br/>official manual; homing; C1"] --> S3
    S3["3. Torch holder on the bench<br/>insulation test E1"] --> S5
    S1 --> S4["4. Fixture + cell plate + boom<br/>coplanarity, 120 mm height"]
    S4 --> S5["5. Mount robot, fixture, tool on CL-01"]
    S1 --> S6["6. Build the WIS + safety chain<br/>bench tests EL-C*, make test"]
    S5 --> S7
    S6 --> S7["7. Wire the cell, grounding,<br/>welder connected but OFF"]
    S7 --> S8["8. Commissioning + calibration<br/>03-commissioning.md (C1–C11, E1–E10)"]
    S8 --> S9["9. Validation: 10 dry cycles,<br/>clearance pass, fault injection (D, F)"]
    S9 --> G{"Go / no-go<br/>04-validation.md §6"}
    G -- go --> S10["10. Live welding by a qualified operator<br/>05-live-welding-handover.md"]
    G -- no-go --> S8
```

Expect a few weeks of calendar time for the machined parts. The datum frame FX-06 needs
grinding in one setup, and the cell base plate is a large plate. Order those first and build
the robot and the WIS while you wait. The learning course follows the same order:
[../learn/09-build-lab.md](../learn/09-build-lab.md).

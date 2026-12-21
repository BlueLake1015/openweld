# Arc One cabinet interface review

[Seven-sheet PDF](cabinet-review.pdf) · [71 signal and interface records](schedule.csv) · [Duet connector extract](duet-connectors.csv) · [Configuration audit](configuration-audit.json)

**Commissioning hold.** The pinned [Arc One configuration](../../../../openweld/tracking/arc_one_config.g.txt#L38) assigns two Y motors but configures the Y endstop twice. In the [3.5.4 handler](https://github.com/Duet3D/RepRapFirmware/blob/0690b443365cab95abfb03db182718df672b3c5c/src/Endstops/EndstopsManager.cpp#L409-L434) each pin-based definition deletes the previous axis object. If both assignments succeed, only io7.in remains. [SwitchEndstop](https://github.com/Duet3D/RepRapFirmware/blob/0690b443365cab95abfb03db182718df672b3c5c/src/Endstops/SwitchEndstop.cpp#L65-L108) supports multiple ports in a single definition. Its [trigger selection](https://github.com/Duet3D/RepRapFirmware/blob/0690b443365cab95abfb03db182718df672b3c5c/src/Endstops/SwitchEndstop.cpp#L134-L205) uses port order to select individual drivers.

The review candidate is one Y definition with the ordered pair `!io6.in+!io7.in` instead of two separate definitions. The [regression test](../../../../tests/test_pilot_electrical.py) checks this change on an in-memory copy. The original source is unchanged. The check confirms the counts only. **Physical switch pairing, polarity, active firmware version, independent stops and loss of signal are unverified.** Confirm these with qualified personnel on an isolated test setup before any homing decision. J20.4, previously assigned for welder control, remains disconnected in this design.

## Sheet index

| Sheet | Scope |
|---|---|
| [EC-01](EC-01.svg) | Profiler, controller, registration and logging boundaries |
| [EC-02](EC-02.svg) | Duet 6HC v1.02 winding labels and four driver connector references |
| [EC-03](EC-03.svg) | Endstop signals, Y commissioning hold and reserved output |
| [EC-04](EC-04.svg) | Proposed auxiliary feedback terminal strip XFB |
| [EC-05](EC-05.svg) | TaktFlow to OW-MON logic harnesses |
| [EC-06](EC-06.svg) | Independent OW-ISO test fixture and dummy pairs |
| [EC-07](EC-07.svg) | Required protective functions with open endpoints |

The PDF is a signal-level design. **No mains, energized installation or safety wiring release.** OEM MAP records describe board references. BENCH is isolated test work only. SIM ONLY refers to memory-backed test code. HOLD and BLOCKED items must remain out of service. REVIEW and OPEN are pending. These designations do not authorize any physical connection.

The [Duet schematic source](https://github.com/Duet3D/Duet3-Mainboard-6HC/tree/e19bf75ebb6a777963d69182e72e1b582f9c334d/Duet3_Mainboard_6HC_v1.02) is the source for connector numbers. Review the [original licence and additional Duet3D terms](https://github.com/Duet3D/Duet3-Mainboard-6HC/blob/e19bf75ebb6a777963d69182e72e1b582f9c334d/LICENSE) and [endstop documentation](https://docs.duet3d.com/User_manual/Connecting_hardware/Sensors_endstops). Board revisions and actual harnesses must be confirmed. EC-02 uses the M584 mapping rather than inconsistent motor comments. Both Y switch identities on EC-03 are proposed.

Run `python tools/pilot_cabinet.py` from the repository root with CairoSVG and pdfunite. Add `--extract-duet` with KiCad CLI available after `python tools/fetch_arc_one.py` to refresh the connector table. The checker only parses the reference M584 and M574 forms. The generator and tests leave the upstream machine configuration untouched.

The remaining inputs for fully dimensioned power and safety drawings are installation voltage and earthing system, fault current, exact bill of materials, load and cable data, motor and retention requirements, approved OEM interfaces, protective devices, required safety functions, and measured stopping and restart behavior. Consult the [site validation register](../validation.csv) and [pilot guide](../../../../docs/build/09-arc-one-pilot.md) before further work.

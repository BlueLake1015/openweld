"""What each fault means and what the operator does about it. Used by the screen and the command line."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

FAULTS: dict[str, tuple[str, str]] = {
    "PREFLIGHT": ("The job cannot start", "Read the list of problems and fix them. Nothing has moved."),
    "OPERATOR": ("Stopped by the operator", "Start again when ready."),
    "STOPPED": ("Stopped on the screen", "Check the weld before you start again."),
    "ESTOP": ("E-stop or door circuit is open", "Find the reason. Release the E-stop, close the door, press reset, then switch on."),
    "DOOR": ("The door is open", "Close the door, press reset, then switch on."),
    "KEY": ("The key is in the wrong position", "Dry run needs DRY, welding needs LIVE. Take the key out when you leave."),
    "TRIP": ("The torch has hit something", "Look at the torch, wire and clamps. Seat the coupling by hand, then check the torch position."),
    "GAS": ("No shielding gas", "Check cylinder, valve and hose. The weld made without gas must be ground out."),
    "FUME": ("Fume extraction is not working", "Check fan, filter and duct. Wait until the air is clear before you open the door."),
    "NO_ARC": ("The arc did not start", "Check wire, return cable and gas. Cut the wire to length, there may be too much wire at the plate."),
    "ARC_LOST": ("The arc went out", "Check wire feed and contact tip. Grind the end of the weld before you go on."),
    "STUBBED": ("The wire is stuck in the plate", "The wire feeds faster than it melts. Cut the wire. Check voltage and wire feed settings."),
    "ARC_STUCK": ("The arc did not stop with the trigger", "The welder's mains was cut. Do not weld again until the welder and relay K1 are checked."),
    "WIRE_STUCK": ("The wire is frozen to the weld", "Cut the wire by hand before the torch moves. Then press the lift button."),
    "TOUCH_CIRCUIT": ("The touch circuit does not work", "Check that the wire does not touch anything, the return cable is on, and lead S+ goes to the torch."),
    "TOUCH_MISMATCH": ("Scanner and wire disagree about the plate height", "Cut the wire to the right length. If it happens again, calibrate the scanner."),
    "NO_CONTACT": ("The wire did not find the plate", "Check the plate position and the wire length. Rust or scale can stop the contact: grind the spot."),
    "DRAG": ("The torch touched something in the dry run", "Check clamps, plate and wire length. Do not weld before a clean dry run."),
    "SCAN": ("The seam was not found", "Check the plate position, the scanner window and that the job matches the joint."),
    "TRACKING": ("The seam was lost while welding", "Look for a bad tack, spatter on the window or a moved plate. Grind the end before you go on."),
    "ARC_BALANCE": ("The weld runs to one side of the groove", "The plate has moved or the scanner is off. Grind the end, then do a new dry run."),
    "MOTION": ("An axis did not follow", "Look for something in the way. Switch on again. If it returns, check motor cable and screw."),
    "HB_TIMEOUT": ("The supervisor lost contact with this program", "Check the USB cable and restart the program."),
    "INTERLOCK": ("A relay did not follow its command", "The welder's mains was cut. Call maintenance: relay K1 or K2 may have welded contacts."),
    "TRIGGER_REFUSED": ("The supervisor did not allow the arc", "The reason is in the detail line, for example WELDER_START: wait a few seconds."),
    "WELDER": ("The welder settings were refused", "Reset the supervisor and start again."),
    "ARM_REFUSED": ("The supervisor is not ready", "Look at the check list: E-stop, door and torch coupling must be good."),
    "DEVICE": ("A device stopped answering", "Check the cables of the motion card, supervisor and scanner."),
}


def explain(code: str) -> tuple[str, str]:
    return FAULTS.get(code, (code, "Unknown fault. Write down the message and ask for help."))

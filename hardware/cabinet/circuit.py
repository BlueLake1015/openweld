"""The complete cabinet circuit as data. Drawings, wire lists, parts and the fault study all come from here.

A sheet is a list of columns. A column runs from top to bottom and strings together
net names, single pins and two-pin elements. Neighbours in a column are connected.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from dataclasses import dataclass, field

from ..board.schematic import CONNECTORS as BOARD


@dataclass(frozen=True)
class Net:
    name: str


@dataclass(frozen=True)
class Pin:
    dev: str
    pin: str

    @property
    def id(self) -> str:
        return f"{self.dev}:{self.pin}"


@dataclass(frozen=True)
class Two:
    """An element with two pins. kind: no, nc, coil, fuse, load, ssr, main."""

    dev: str
    a: str
    b: str
    kind: str

    @property
    def top(self) -> Pin:
        return Pin(self.dev, self.a)

    @property
    def bottom(self) -> Pin:
        return Pin(self.dev, self.b)


@dataclass(frozen=True)
class Device:
    name: str
    type: str
    where: str = "plate"  # plate, door (cabinet door), field, welder box
    cable: str = ""  # field devices: the cable that carries their wires
    qty: int = 1
    note: str = ""


@dataclass
class Sheet:
    title: str
    columns: list[list]
    note: str = ""
    table: bool = False
    area: float = 0.75  # wire cross-section in mm2
    kind: str = "control"  # mains, power, control: sets the wire colour


def no(dev, a, b): return Two(dev, a, b, "no")  # noqa: E704
def nc(dev, a, b): return Two(dev, a, b, "nc")  # noqa: E704
def coil(dev, a="A1", b="A2"): return Two(dev, a, b, "coil")  # noqa: E704
def fuse(dev, a="1", b="2"): return Two(dev, a, b, "fuse")  # noqa: E704
def load(dev, a, b): return Two(dev, a, b, "load")  # noqa: E704
def ssr(dev, a, b): return Two(dev, a, b, "ssr")  # noqa: E704
def main(dev, a, b): return Two(dev, a, b, "main")  # noqa: E704


LC1D = "Schneider LC1D09BL, 24 V DC, 2.4 W"
MCB = "Miniature circuit breaker, 1 pole, 6 kA, "
FT = "Fuse terminal 5 x 20 mm with "
DEVICES: dict[str, Device] = {
    # mains
    "Q0": Device("Main switch", "Switch disconnector 25 A, 2 poles, red/yellow, lockable, on the plate with a shaft to the door"),
    "F11": Device("Control supplies", MCB + "C4"),
    "F12": Device("Motor supply", MCB + "C10", note="The power supply draws up to 60 A for a moment at switch-on"),
    "F13": Device("PC outlet", MCB + "B6"),
    "F14": Device("Fume fan", MCB + "C6"),
    "XS1": Device("Outlet for PC and screen", "DIN rail socket 230 V, type to suit the country"),
    "KM4": Device("Fan contactor", LC1D),
    "M5": Device("Fume fan", "See the airflow calculation in hardware/mechanical", "field", "W47"),
    # supplies
    "G1": Device("24 V control supply", "Mean Well NDR-120-24, 5 A"),
    "G2": Device("36 V motor supply", "Mean Well LRS-350-36, 9.7 A", note="Not 48 V: the drives allow 50 V at most"),
    "G3": Device("5 V supply for card and encoders", "Mean Well HDR-15-5, 2.4 A"),
    "F20": Device("Motor supply", FT + "10 A T"),
    "F21": Device("X drive", FT + "5 A T"),
    "F22": Device("Y left drive", FT + "5 A T"),
    "F23": Device("Y right drive", FT + "5 A T"),
    "F24": Device("Z drive", FT + "5 A T"),
    "F31": Device("Safety circuit", FT + "2 A T"),
    "F32": Device("Supervisor board", FT + "2 A T"),
    "F33": Device("Door lock, fan", FT + "2 A T"),
    "F34": Device("Scanner", FT + "2 A T"),
    "F35": Device("Motion card inputs", FT + "1 A T"),
    # safety
    "K0": Device("Safety relay", "Pilz PNOZ s4 24VDC 3n/o 1n/c (750104)", note="Mode: short detection on, monitored start"),
    "S1": Device("E-stop on the cabinet", "Red mushroom on yellow, latching, 2 NC positive opening, EN ISO 13850", "door", "W80"),
    "S2": Device("E-stop at the cell door", "As S1, in its own box", "field", "W43"),
    "S3": Device("Door lock", "Omron D4SL-N4QFA-D, locks by spring, opens with power", "field", "W42", note="Contact block Q: 3 NC + 2 NC/1 NO"),
    "S4": Device("Key DRY / LIVE", "Key switch, 2 positions, 3 NO, key removable in DRY only", "door", "W80"),
    "S5": Device("Reset", "Push button blue, 1 NO", "door", "W80"),
    "S6": Device("Unlock door", "Push button white, 1 NO", "door", "W80"),
    "KM1": Device("Motor contactor 1", LC1D),
    "KM2": Device("Motor contactor 2", LC1D + ", with auxiliary block LADN20 (2 NO)"),
    "KM3": Device("Welder contactor", "Schneider LC1D32BL, 24 V DC, in its own box in the welder supply", "field", "W48", note="Check the size against the welder's rating plate"),
    "K1": Device("Weld trigger relay", "Finder 7S.14.9.024.4220, forcibly guided"),
    "K2": Device("Touch circuit relay", "Finder 7S.14.9.024.4220, forcibly guided"),
    "K5": Device("Z brake relay", "Finder 38.51.7.024.0050, 6 A"),
    "Y1": Device("Z motor brake", "24 V DC, closes without power", "field", "W25"),
    "V1": Device("Brake suppressor", "Varistor or TVS, 33 V stand-off, on the relay terminals"),
    "V2": Device("Door lock suppressor", "Diode 1N4007 on the terminals of the lock coil"),
    # boards
    "A1": Device("Motion card", "Mesa 7I95T"),
    "A2": Device("Weld supervisor", "OpenWeld OW-WS1 with Raspberry Pi Pico"),
    "A11": Device("X drive", "StepperOnline DM556T", note="Switches: 3.8 A peak, half current at standstill, 3200 steps"),
    "A12": Device("Y left drive", "StepperOnline DM556T", note="As A11"),
    "A13": Device("Y right drive", "StepperOnline DM556T", note="As A11"),
    "A14": Device("Z drive", "StepperOnline DM556T", note="As A11"),
    "M1": Device("X motor", "See hardware/mechanical/bought.csv", "field", "W11"),
    "M2": Device("Y left motor", "See hardware/mechanical/bought.csv", "field", "W12"),
    "M3": Device("Y right motor", "See hardware/mechanical/bought.csv", "field", "W13"),
    "M4": Device("Z motor", "See hardware/mechanical/bought.csv", "field", "W14"),
    "B11": Device("X encoder", "1000 lines, differential, 5 V", "field", "W21"),
    "B12": Device("Y left encoder", "1000 lines, differential, 5 V", "field", "W22"),
    "B13": Device("Y right encoder", "1000 lines, differential, 5 V", "field", "W23"),
    "B14": Device("Z encoder", "1000 lines, differential, 5 V", "field", "W24"),
    # field
    "S8": Device("Gas pressure", "Pressure switch, closes above 1 bar", "field", "W46"),
    "S9": Device("Fume airflow", "Differential pressure switch across the fan, closes with flow", "field", "W45"),
    "S10": Device("Torch trip coupling", "Pin circuit of the coupling, H02", "field", "W41"),
    "S11": Device("Home X", "Original Arc One switch, NC contact", "field", "W31"),
    "S12": Device("Home Y left", "Original Arc One switch, NC contact", "field", "W32"),
    "S13": Device("Home Y right", "Original Arc One switch, NC contact", "field", "W33"),
    "S14": Device("Home Z", "Original Arc One switch, NC contact", "field", "W34"),
    "H1": Device("Stack light", "Green, amber, blue, red, LED 24 V, common plus", "field", "W44"),
    "B1": Device("Arc current sensor", "Open-loop Hall, 5 V ratiometric, 400 A, e.g. Tamura L01Z400S05", "field", "W64"),
    "B2": Device("Arc voltage sensor", "Isolated converter, 0 to 100 V in, 0 to 5 V out, 24 V supply, DIN rail"),
    "F41": Device("Arc voltage plus", "In-line fuse 0.1 A, 250 V, at the feeder", "field", "W66"),
    "F42": Device("Arc voltage minus", "In-line fuse 0.1 A, 250 V, at the work lead", "field", "W66"),
    "B5": Device("Laser scanner", "Micro-Epsilon LLT30x0-25/BL, 24 V", "field", "W51"),
    "E1": Device("Torch", "Welding circuit plus (MIG)", "field", "W61"),
    "E2": Device("Work clamp on the fixture", "Welding circuit minus (MIG)", "field", "W62"),
    "W1": Device("MIG welder, feeder", "See the requirements in the guide", "field", "W65"),
    "PC": Device("Control PC", "x86, two gigabit network ports, LinuxCNC", "field", "W71"),
    "EA1": Device("PE bar", "Protective earth bar in the cabinet"),
}  # fmt: skip

X = {f"{c}.{i}": n for c, (_, nets) in BOARD.items() for i, n in enumerate(nets, 1)}  # board pin -> signal


def A2(pin: str, signal: str) -> Pin:
    """Pin of the supervisor board. Fails if the board has another signal there."""
    if X[pin] != signal:
        raise ValueError(f"A2:{pin} is {X[pin]}, not {signal}")
    return Pin("A2", pin)


# Motion card: function -> terminal. motion/hal/mesa.hal uses the same numbers (checked by a test).
INPUTS = {"home-0": 0, "home-1": 1, "home-2": 2, "home-3": 3, "safe": 4, "trip-ok": 5, "drives-on": 6, "relay-off": 7}
OUTPUTS = {"brake": 0, "motion-ok": 1, "door-idle": 2}


def card_in(function: str) -> Pin:
    n = INPUTS[function]
    return Pin("A1", f"TB6.{n // 2 * 3 + n % 2 + 1}")


def card_out(function: str) -> Two:
    n = OUTPUTS[function]
    return ssr("A1", f"TB5.{14 + 2 * n}", f"TB5.{13 + 2 * n}")


AXES = [("A11", "M1", "B11"), ("A12", "M2", "B12"), ("A13", "M3", "B13"), ("A14", "M4", "B14")]
N, P = Net, Pin


def _sheets() -> list[Sheet]:
    mains = [
        [P("XM", "L"), main("Q0", "1", "2"), N("L")],
        [P("XM", "N"), main("Q0", "3", "4"), N("N")],
        [P("XM", "PE"), P("EA1", "1")],
        [N("L"), fuse("F11"), N("L11")],
        [N("L11"), P("G1", "L")],
        [N("L11"), P("G3", "L")],
        [N("L"), fuse("F12"), P("G2", "L")],
        [N("L"), fuse("F13"), P("XS1", "L")],
        [N("L"), fuse("F14"), main("KM4", "1", "2"), P("M5", "L")],
        [N("N"), main("KM4", "3", "4"), P("M5", "N")],
        [N("N"), P("G1", "N")],
        [N("N"), P("G2", "N")],
        [N("N"), P("G3", "N")],
        [N("N"), P("XS1", "N")],
    ]
    earth = [
        [N("PE"), P("EA1", "2")],
        *[[N("PE"), P(d, "PE")] for d in ("G1", "G2", "XS1", "M5", "PLATE", "DOOR", "FRAME", "FUME")],
        [N("PE"), A2("X1.3", "PE")],
        [N("0V"), P("EA1", "3")],
        [N("0V36"), P("EA1", "4")],
    ]
    motor = [
        [P("G2", "V+"), fuse("F20"), main("KM1", "1", "2"), main("KM1", "3", "4"), main("KM1", "5", "6"),
         main("KM2", "1", "2"), main("KM2", "3", "4"), main("KM2", "5", "6"), N("36V")],
        *[[N("36V"), fuse(f"F{21 + i}"), P(d, "+V")] for i, (d, _, _) in enumerate(AXES)],
        *[[P(d, "GND"), N("0V36")] for d, _, _ in AXES],
        [P("G2", "V-"), N("0V36")],
    ]  # fmt: skip
    control = [
        [P("G1", "V+"), N("24V")],
        [P("G1", "V-"), N("0V")],
        [N("24V"), fuse("F31"), N("24V_S")],
        [N("24V"), fuse("F32"), A2("X1.1", "+24V_IN")],
        [A2("X1.2", "GND"), N("0V")],
        [N("24V"), fuse("F33"), N("24V_L")],
        [N("24V"), fuse("F34"), P("B5", "+24V")],
        [P("B5", "0V"), N("0V")],
        [N("24V"), fuse("F35"), N("24V_M")],
        [P("G3", "V+"), P("A1", "P3.1")],
        [P("G3", "V-"), N("0V")],
        [P("A1", "P3.2"), N("0V")],
    ]
    relay = [
        [N("24V_S"), P("K0", "A1")],
        [P("K0", "A2"), N("0V")],
        [P("K0", "S11"), nc("S1", "11", "12"), nc("S2", "11", "12"), nc("S3", "1", "2"), P("K0", "S12"), N("S12")],
        [P("K0", "S21"), nc("S1", "21", "22"), nc("S2", "21", "22"), nc("S3", "3", "4"), P("K0", "S22")],
        [N("S12"), no("S5", "13", "14"), nc("KM1", "21", "22"), nc("KM2", "21", "22"), nc("KM3", "21", "22"), P("K0", "S34")],
    ]
    outputs = [
        [N("24V_S"), no("K0", "13", "14"), N("24V_SAFE")],
        [N("24V_S"), no("K0", "23", "24"), N("SAFE_KM"), coil("KM1"), N("0V")],
        [N("SAFE_KM"), no("S4", "33", "34"), coil("KM3"), A2("X3.5", "WELDER_A2")],
        [N("24V_S"), no("K0", "33", "34"), coil("KM2"), N("0V")],
        [N("24V_SAFE"), no("KM1", "13", "14"), no("KM2", "13", "14"), N("DRIVES_ON"), no("K5", "11", "14"), N("BRAKE+"), coil("Y1", "1", "2"), N("BRAKE-"), no("KM2", "53", "54"), N("0V")],
        [N("BRAKE+"), load("V1", "1", "2"), N("BRAKE-")],
        [N("24V_M"), card_out("brake"), coil("K5"), N("0V")],
        [N("DRIVES_ON"), card_in("drives-on")],
        [N("24V_SAFE"), card_in("safe")],
        [N("24V_M"), nc("K0", "41", "42"), card_in("relay-off")],
        [N("24V_SAFE"), A2("X1.4", "24V_SAFE")],
    ]
    arc = [
        [A2("X3.1", "K1_CHAIN"), no("S4", "13", "14"), nc("K2", "11", "12"), coil("K1"), A2("X3.2", "K1_A2")],
        [A2("X3.3", "K2_CHAIN"), nc("K1", "11", "12"), coil("K2"), A2("X3.4", "K2_A2")],
        [P("W1", "TRIG1"), no("K1", "33", "34"), no("K1", "43", "44"), P("W1", "TRIG2")],
        [A2("X6.1", "S+"), no("K2", "33", "34"), P("E1", "1")],
        [A2("X6.2", "S-"), no("K2", "43", "44"), P("E2", "1")],
        [A2("X9.1", "FEED_OUT"), P("W1", "FEED+")],
        [A2("X9.2", "GND_A"), P("W1", "FEED-")],
        [A2("X9.3", "VOLT_OUT"), P("W1", "VOLT+")],
        [A2("X9.4", "GND_A"), P("W1", "VOLT-")],
    ]
    inputs = [
        [A2("X2.1", "24V_OUT"), N("24V_I")],
        [N("24V_I"), no("S4", "23", "24"), A2("X2.2", "KEY")],
        [N("24V_I"), nc("S3", "5", "6"), A2("X2.3", "DOOR")],
        [N("24V_I"), no("S8", "1", "2"), A2("X2.4", "GAS")],
        [N("24V_I"), no("S9", "1", "2"), A2("X2.5", "FUME")],
        [A2("X2.6", "24V_OUT"), nc("K1", "21", "22"), A2("X2.7", "K1_FB")],
        [N("24V_I"), nc("K2", "21", "22"), A2("X2.8", "K2_FB")],
        [N("24V_I"), nc("S10", "1", "2"), N("TRIP"), A2("X2.9", "TRIP")],
        [N("TRIP"), card_in("trip-ok")],
        [A2("X2.11", "24V_OUT"), card_out("motion-ok"), A2("X2.10", "MOTION")],
    ]
    loads = [
        [A2("X4.1", "LAMP_COM"), P("H1", "COM")],
        [A2("X4.2", "LAMP_G"), P("H1", "GREEN")],
        [A2("X4.3", "LAMP_A"), P("H1", "AMBER")],
        [A2("X4.4", "LAMP_B"), P("H1", "BLUE")],
        [A2("X4.5", "LAMP_R"), P("H1", "RED")],
        [N("24V_L"), coil("KM4"), A2("X5.2", "FAN_A2")],
        [N("24V_L"), no("S6", "13", "14"), card_out("door-idle"), N("LOCK+"), coil("S3", "9", "10"), N("LOCK-"), A2("X5.3", "UNLOCK_A2")],
        [N("LOCK-"), load("V2", "1", "2"), N("LOCK+")],
    ]
    sensors = [
        [A2("X7.1", "5V_HALL"), P("B1", "+5V")],
        [A2("X7.2", "GND"), P("B1", "0V")],
        [A2("X7.3", "I_ARC"), P("B1", "OUT")],
        [A2("X8.1", "24V_OUT"), P("B2", "+24V")],
        [A2("X8.2", "GND"), P("B2", "0V")],
        [A2("X8.3", "V_ARC"), P("B2", "OUT")],
        [P("W1", "PLUS"), fuse("F41"), P("B2", "IN+")],
        [P("W1", "MINUS"), fuse("F42"), P("B2", "IN-")],
        *[[N("24V_M"), nc(f"S{11 + i}", "1", "2"), card_in(f"home-{i}")] for i in range(4)],
        *[[P("A1", f"TB6.{p}"), N("0V")] for p in (3, 6, 9, 12)],
    ]
    steps, motors, encoders = [], [], []
    for i, (drive, motor_, encoder) in enumerate(AXES):
        b = 6 * i
        for k, (signal, pin) in enumerate((("STEP-", "PUL-"), ("STEP+", "PUL+"), ("DIR-", "DIR-"), ("DIR+", "DIR+"))):
            del signal
            steps.append([P("A1", f"TB3.{b + 2 + k}"), P(drive, pin)])
        motors += [[P(drive, p), P(motor_, p)] for p in ("A+", "A-", "B+", "B-")]
        tb, q = ("TB1", 8 * i) if i < 3 else ("TB2", 0)
        for k, pin in enumerate(("A+", "A-", "0V", "B+", "B-", "5V"), 1):
            encoders.append([P("A1", f"{tb}.{q + k}"), P(encoder, pin)])
    return [
        Sheet("Mains supply, 230 V single phase", mains, "The circuit in the building needs a 16 A breaker and a 30 mA residual current device. The welder has its own supply through KM3.", area=1.5, kind="mains"),
        Sheet("Protective earth and 0 V", earth, "0 V of all supplies is joined to PE here and nowhere else. The welding circuit is not connected to PE in the cabinet.", area=2.5, kind="earth"),
        Sheet("Motor supply, 36 V", motor, "Three poles of each contactor in series, because they switch direct current.", area=1.5, kind="power"),
        Sheet("Control supplies", control, area=1.0),
        Sheet("Safety relay", relay, "E-stop and door each open both channels. KM1, KM2 and KM3 must have dropped out before a restart."),
        Sheet("What the safety relay switches", outputs, "Without the relay: no motor supply, no brake release, no trigger, no welder mains. No software involved. The brake is switched on both wires, so one short cannot hold it open."),
        Sheet("Arc trigger, touch circuit, welder settings", arc, "MIG: the torch is plus. S+ must go to the torch."),
        Sheet("Supervisor inputs", inputs),
        Sheet("Lamps, fan, door lock", loads, "The door opens only while the button is held, the machine is idle and the supervisor agrees."),
        Sheet("Arc sensors, home switches", sensors),
        Sheet("Step and direction, card to drives", steps, "Twisted pairs, at least 100 mm away from motor cables.", table=True, area=0.25),
        Sheet("Motors", motors, "Shielded cables, shield on PE at both ends. Swap A+ and A- if a motor turns the wrong way.", table=True, area=0.75, kind="power"),
        Sheet("Encoders", encoders, "Shielded twisted pairs, shield on PE at the cabinet. Set the card's jumpers to differential.", table=True, area=0.14),
    ]  # fmt: skip


SHEETS = _sheets()
EXTRA_CABLES = [
    ("W52", "B5 Laser scanner", "PC, second network port", "Maker's Ethernet cable"),
    ("W71", "A1 Motion card", "PC, first network port", "Ethernet CAT5e or better, shielded, direct"),
    ("W72", "A2 Weld supervisor", "PC", "USB cable with an isolator, 5 m at most"),
    ("W63", "E2 Fixture", "W1 Welder minus, through sensor B1", "Welding cable 50 mm2"),
    ("W48L", "KM3 Welder contactor", "W1 Welder mains input", "To suit the welder"),
]
LOCAL = {"W1:PLUS", "F41:1", "W1:MINUS", "F42:1"}  # joined at the feeder, not through the cabinet
DISTRIBUTED = {"L", "N", "PE", "24V", "0V", "24V_S", "24V_L", "24V_M", "36V", "0V36", "24V_SAFE", "24V_I"}


@dataclass
class Wiring:
    nets: dict[str, list[Pin]] = field(default_factory=dict)  # name -> pins in drawing order
    number: dict[str, int] = field(default_factory=dict)
    sheet_of: dict[str, int] = field(default_factory=dict)
    terminals: dict[tuple[str, str], tuple[str, int, str, int]] = field(default_factory=dict)  # (net, field pin) -> strip, no, cable, core
    wires: list[dict] = field(default_factory=list)

    def net_of(self, pin: Pin) -> str:
        return next(n for n, pins in self.nets.items() if pin in pins)


STRIP = {"W80": "XD", "W66": "XW", "W61": "XW", "W62": "XW", "W65": "XW", "W47": "XP", "W11": "XP", "W12": "XP", "W13": "XP", "W14": "XP"}
COLOUR = {"mains": "black", "earth": "green-yellow", "power": "black", "control": "dark blue"}


def solve() -> Wiring:
    """Join everything that touches, number the nets, and give every field wire a terminal and a cable core."""
    parent: dict = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    order: list = []
    where: dict = {}
    for s, sheet in enumerate(SHEETS, 1):
        for column in sheet.columns:
            for above, below in zip(column, column[1:], strict=False):
                a = above.bottom if isinstance(above, Two) else above
                b = below.top if isinstance(below, Two) else below
                parent[find(b)] = find(a)
                for x in (a, b):
                    order.append(x)
                    where.setdefault(x, s)
    w = Wiring()
    groups: dict = {}
    for x in dict.fromkeys(order):
        groups.setdefault(find(x), []).append(x)
    count: dict[int, int] = {}
    for members in groups.values():
        names = [m.name for m in members if isinstance(m, Net)]
        if len(set(names)) > 1:
            raise ValueError(f"nets joined by mistake: {names}")
        pins = [m for m in members if isinstance(m, Pin)]
        s = min(where[m] for m in members)
        count[s] = count.get(s, 0) + 1
        number = s * 100 + count[s]
        name = names[0] if names else str(number)
        w.nets[name], w.number[name], w.sheet_of[name] = pins, number, s
    used: dict[str, int] = {}
    cores: dict[str, int] = {}
    for name, pins in w.nets.items():
        sheet = SHEETS[w.sheet_of[name] - 1]
        colour = {"N": "light blue"}.get(name, COLOUR[sheet.kind])
        if name == "PE":
            colour = "green-yellow"
        points = []
        for p in pins:
            d = DEVICES.get(p.dev)
            if d and d.cable and p.id not in LOCAL:
                strip = STRIP.get(d.cable, "XF")
                used[strip] = used.get(strip, 0) + 1
                cores[d.cable] = cores.get(d.cable, 0) + 1
                w.terminals[name, p.id] = (strip, used[strip], d.cable, cores[d.cable])
                points.append(f"{strip}:{used[strip]}")
            else:
                points.append(p.id)
        if name in DISTRIBUTED:
            pairs = [(f"XV:{name}", q) for q in points]
        else:
            pairs = list(zip(points, points[1:], strict=False))
        for a, b in pairs:
            w.wires.append({"number": w.number[name], "net": name, "from": a, "to": b, "colour": colour, "mm2": sheet.area})
    return w


def problems(w: Wiring) -> list[str]:
    out = []
    seen: dict[str, str] = {}
    for name, pins in w.nets.items():
        if len(pins) < 2:
            out.append(f"net {name} has only one end")
        for p in pins:
            if p.id in seen:
                out.append(f"{p.id} is on nets {seen[p.id]} and {name}")
            seen[p.id] = name
            if p.dev not in DEVICES and p.dev not in ("XM", "PLATE", "DOOR", "FRAME", "FUME"):
                out.append(f"unknown device {p.dev}")
    drawn = {e.dev for s in SHEETS for c in s.columns for e in c if not isinstance(e, Net)}
    out += [f"{d} is in the parts list but not drawn" for d in DEVICES if d not in drawn and d not in ("PC",)]
    clamps: dict[str, int] = {}
    for wire in w.wires:
        for end in (wire["from"], wire["to"]):
            if not end.startswith("XV:"):
                clamps[end] = clamps.get(end, 0) + 1
    out += [f"{n} wires on {end}, at most 2 fit" for end, n in clamps.items() if n > 2]
    return out

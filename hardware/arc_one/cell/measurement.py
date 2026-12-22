"""Generate an editable signal schematic and verify its exported nets against LC-02."""

# SPDX-License-Identifier: Apache-2.0
import csv
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from .boards import ROOT, font, ident, point

NAME = "OW-FB4"
AXES = ("X", "Y1", "Y2", "Z")


def assignments(i):
    axis = AXES[i]
    n = 8 * (i % 3)
    rail = f"V5_{axis}"
    gnd = "L0V"
    lines = [
        (14, "A+", "QA", 1),
        (6, "A-", "/QA", 2),
        (13, "B+", "QB", 4),
        (5, "B-", "/QB", 5),
        (12, "Z+", "IDX", 7),
        (4, "Z-", "/IDX", 8),
    ]
    encoder = [(pin, label, axis + "_" + label) for pin, label, _, _ in lines]
    mesa = [(n + pin, label + str(i), axis + "_" + key) for _, key, label, pin in lines]
    encoder.extend(
        [
            (7, "+5V", rail),
            (8, "+5V", rail),
            (2, "0V", gnd),
            (9, "0V", gnd),
            (3, "E-", axis + "_ALARM"),
            (11, "P", None),
            (10, "Q", None),
            (1, "CAL", None),
            (15, "Reserved", None),
            ("SH", "Case", "FIELD_GND"),
        ]
    )
    mesa.extend([(n + 6, "+5V", None), (n + 3, "GND", gnd)])
    block = [
        (1, "5V branch", rail),
        (2, "Return", gnd),
        (3, "Screen", "FIELD_GND"),
        (4, "Park E-", axis + "_ALARM"),
    ]
    home = [(1, "Feed", "F24"), (2, "NC", axis + "_HOME")]
    return encoder, mesa, block, home


class Sheet:
    def __init__(self, project=NAME):
        self.project = project
        self.sheet = ident(project)
        self.items = []
        self.library = []
        self.pins = {}
        self.serial = 0

    def uid(self):
        self.serial += 1
        return ident(self.project + str(self.serial))

    def text(self, x, y, msg, h=1.45):
        self.items.append(
            f'(text "{msg}" (at {point(x, y)} 0) (effects (font (size {h} {h})) (justify left bottom)) (uuid {self.uid()}))'
        )

    def port(self, ref, value, x, y, rows):
        # A cabinet boundary is represented by a connector, with the printed pin numbers.
        key = "Port_" + ref
        lib = [
            f'(symbol "{key}" (pin_names (offset 1)) (in_bom yes) (on_board yes)',
            f'(property "Reference" "J" (at 0 5.08 0) {font()}) (property "Value" "{key}" (at 0 2.54 0) {font()})',
            f'(symbol "{key}_1_1" (rectangle (start {point(-4, 0.85)}) (end {point(4, 1 - 2 * len(rows))}) (stroke (width .25) (type default)) (fill (type background)))',
        ]
        inst = [
            f'(symbol (lib_id "OW:{key}") (at {point(x, y)} 0) (unit 1) (in_bom yes) (on_board yes) (uuid {self.uid()})',
            f'(property "Reference" "{ref}" (at {point(x, y - 3.1)} 0) {font(1.45)})',
            f'(property "Value" "{value}" (at {point(x, y - 1.9)} 0) {font(1.3)})',
        ]
        for j, (pin, name, net) in enumerate(rows):
            cy = y + 2 * j
            lib.append(
                f'(pin passive line (at {point(6, -2 * j)} 180) (length 5.08) (name "{name}" {font(1.25)}) (number "{pin}" {font()}))'
            )
            inst.append(f'(pin "{pin}" (uuid {self.uid()}))')
            self.pins[ref, str(pin)] = (value, name, net)
            if net:
                self.items.append(
                    f"(wire (pts (xy {point(x + 6, cy)}) (xy {point(x + 12, cy)})) (stroke (width 0) (type default)) (uuid {self.uid()}))"
                )
                self.items.append(
                    f'(label "{net}" (at {point(x + 12, cy)} 0) (effects (font (size 1.24 1.24)) (justify left bottom)) (uuid {self.uid()}))'
                )
            else:
                self.items.append(f"(no_connect (at {point(x + 6, cy)}) (uuid {self.uid()}))")
        self.library.append("\n".join(lib + ["))"]))
        self.items.extend(
            inst
            + [
                f'(instances (project "{self.project}" (path "/{self.sheet}" (reference "{ref}") (unit 1)))))'
            ]
        )

    def draw(self):
        self.text(
            7,
            8,
            "OPENWELD     /     OW-FB4      +      Linear feedback and independent home inputs",
            2.7,
        )
        self.text(
            7,
            11,
            "HOLD     Digital QUANTiC D pinout only     /     Mesa 7I95T v1.1     /     Signal allocation     /     No machine or safety release",
            1.65,
        )
        for i, axis in enumerate(AXES):
            x = 13 + 38 * i
            j = i + 1
            enc, mesa, block, home = assignments(i)
            self.text(x - 5, 16, f"0{j}     {axis}    /    Encoder {i}", 2)
            self.port(f"ENC{j}", "Digital D15", x, 21, enc)
            self.port(f"J{j}", f"CNC1 TB{1 + i // 3}", x, 57, mesa)
            self.port(f"XT{j}", "Field boundary", x, 77, block)
            self.port(f"LS{j}", "Home contact", x, 89, home)
        self.port(
            "J5",
            "CNC1 TB6",
            13,
            98,
            [
                (1, "IN0", "X_HOME"),
                (2, "IN1", "Y1_HOME"),
                (3, "COM01", "F0V"),
                (4, "IN2", "Y2_HOME"),
                (5, "IN3", "Z_HOME"),
                (6, "COM23", "F0V"),
            ],
        )
        self.port("XT5", "Field branch", 51, 98, [(1, "+24V", "F24"), (2, "Return", "F0V")])
        self.text(46, 104, "XT1 to XT4 are protected supply and termination boundaries.")
        self.text(46, 106, "XT5 serves only the four reference contacts. Check wetting current.")
        self.text(46, 108, "Keep field return, chassis and encoder common distinct in this sheet.")
        self.text(84, 97, "No CNC1 +5 V tap. Check cable voltage drop under load.")
        self.text(84, 99, "E- parked pending receiver design. No alarm coverage.")
        self.text(84, 101, "Order, shielding, ratings and protection require review.")
        self.text(84, 103, "LS numbers denote logical contacts pending switch selection.")
        return self

    def save(self):
        folder = ROOT / self.project
        folder.mkdir(exist_ok=True)
        (folder / (self.project + ".kicad_pro")).write_text(
            '{"meta":{"filename":"' + self.project + '.kicad_pro","version":1}}\n'
        )
        (folder / "sym-lib-table").write_text(
            '(sym_lib_table (lib (name "OW")(type "KiCad")(uri "${KIPRJMOD}/OW.kicad_sym")(options "")(descr "")))\n'
        )
        (folder / "OW.kicad_sym").write_text(
            "\n".join(
                [
                    "(kicad_symbol_lib (version 20230121) (generator kicad_symbol_editor)",
                    *self.library,
                    ")",
                ]
            )
            + "\n"
        )
        sch = self.project + ".kicad_sch"
        (folder / sch).write_text(
            "\n".join(
                [
                    f'(kicad_sch (version 20230121) (generator eeschema) (uuid {self.sheet}) (paper "A3") (title_block (title "{self.project} / Signal review HOLD") (rev "A"))',
                    "(lib_symbols",
                    *(s.replace('(symbol "', '(symbol "OW:', 1) for s in self.library),
                    ")",
                    *self.items,
                    '(sheet_instances (path "/" (page "1"))) )',
                ]
            )
            + "\n"
        )

        def cli(*args):
            subprocess.run(["kicad-cli", "sch", *args, sch], cwd=folder, check=True)

        cli("erc", "--exit-code-violations", "-o", "erc.rpt")
        cli("export", "pdf", "-o", self.project + ".pdf")
        with tempfile.TemporaryDirectory() as d:
            xml = d + "/pins.xml"
            cli("export", "netlist", "--format", "kicadxml", "-o", xml)
            actual = {
                (node.get("ref"), node.get("pin")): net.get("name").lstrip("/")
                for net in ET.parse(xml).findall(".//nets/net")
                for node in net.findall("node")
            }
        if set(actual) != set(self.pins):
            raise ValueError("unaccounted pin")
        with (folder / "pins.csv").open("w") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(["ref", "pin", "device", "function", "net"])
            for pair, (value, name, net) in self.pins.items():
                if actual[pair] != net and not (net is None and actual[pair].startswith("unconnected-")):
                    raise ValueError(pair)
                writer.writerow([*pair, value, name, actual[pair]])
        if self.project != NAME:
            return
        with (ROOT / "interfaces.csv").open() as f:
            rows = [r for r in csv.DictReader(f) if r["sheet"] == "LC-02"]
        if len(rows) != 16:
            raise ValueError("incomplete LC-02")
        for r in rows:
            i = AXES.index(r["from"].removeprefix("ENC-"))
            device, pin = r["to"].split(".")
            if self.pins[f"J{i + 1}", pin][:2] != (device, r["function"]):
                raise ValueError(r)


if __name__ == "__main__":
    Sheet().draw().save()

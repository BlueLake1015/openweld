"""Generate a detached B22 harness continuity fixture. Use a separate card at each end."""

# SPDX-License-Identifier: Apache-2.0
from .boards import Board
from .review import review


def build():
    b = Board(
        "OW-B22",
        64,
        98,
        [
            (20, 18, "OW-B22 A   /   Detached continuity fixture   /   No power or machine connection"),
            (
                20,
                25,
                "Cable J3 through J7 on left. Probe J13 through J17 on right. Square pad marks pin 1.",
            ),
            (
                20,
                169,
                "Each return stays separate. Fit one card at each end of a disconnected B22 loom.",
            ),
        ],
    )
    b.holes()
    b.silk(112, 45, "OW-B22 A   /   UNPOWERED", 1.1)
    b.silk(112, 133, "CABLE            PROBE")
    for j, signals in enumerate(
        ["XA XB Y1A Y1B", "Y2A Y2B ZA ZB", "STROBE WINDOW VALID GRAY0", "GRAY1 GRAY2", "GRAY4 GRAY3"], 3
    ):
        nets = [f"RET{j}", *signals.split()]
        y = 53 + 16 * (j - 3)
        for k, x, sx in [(j, 89, 34), (j + 10, 135, 73)]:
            b.add(
                f"J{k}",
                "LOOM" if k == j else "PROBE",
                f"H{len(nets)}",
                x,
                y,
                sx,
                18 + (j - 3) * 10,
                nets,
            )
        for pin, net in enumerate(nets, 1):
            b.connect(f"J{j}.{pin}", f"J{j + 10}.{pin}", width=0.4)
            b.silk(112, y + (pin - 1) * 2.54, net)
    b.save()
    review(b.name)


if __name__ == "__main__":
    build()

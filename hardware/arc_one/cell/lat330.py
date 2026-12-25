"""Generate and inspect the alternate passive low-voltage test carrier."""

# SPDX-License-Identifier: Apache-2.0
from .latch_board import ROOT, build
from .review import review

if __name__ == "__main__":
    build(fast=True)
    review("OW-LAT330", directory=ROOT.parent / "variants")

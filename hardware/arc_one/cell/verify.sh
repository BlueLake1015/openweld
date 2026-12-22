#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Read-only KiCad CLI review of the cell projects. No plot or board updates.
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for board in OW-*/OW-*.kicad_sch; do
    echo "$board"
    kicad-cli sch erc --exit-code-violations -o "$tmp/erc.rpt" "$board"
    pcb=${board%.kicad_sch}.kicad_pcb
    if [[ -f "$pcb" ]]; then
        kicad-cli pcb drc --refill-zones --schematic-parity --exit-code-violations -o "$tmp/drc.rpt" "$pcb"
    fi
done

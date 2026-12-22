#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build the isolated software simulators locally. Never installs a controller.
set -euo pipefail
cd "$(dirname "$0")/.."
version=dd35fae5004b5c678a8e31d0afe96fd504f7166b
mkdir -p build
if [[ -z "${MATIEC:-}" ]]; then
    MATIEC="$PWD/build/matiec"
    if [[ ! -e "$MATIEC" ]]; then
        scratch=$(mktemp -d "$PWD/build/compiler.XXXXXX")
        trap 'rm -rf "$scratch"' EXIT
        if [[ -d external/matiec ]]; then
            grep -Fxq "$version" external/MATIEC_REVISION
            cp -R external/matiec "$scratch/source"
        else
            git init -q "$scratch/source"
            git -C "$scratch/source" fetch --quiet --depth=1 https://github.com/beremiz/matiec.git "$version"
            git -C "$scratch/source" checkout --quiet --detach FETCH_HEAD
            [[ $(git -C "$scratch/source" rev-parse HEAD) == "$version" ]]
        fi
        mv "$scratch/source" "$MATIEC"
    fi
    if [[ ! -x "$MATIEC/iec2c" ]]; then
        (cd "$MATIEC" && autoreconf -i && ./configure && make -j2)
    fi
fi
MATIEC=$(realpath "$MATIEC")
make -C motion test
make -C firmware/process_sim peer MATIEC="$MATIEC"
cmp build/process/trials.csv docs/results/bench/process.csv
python3 -c 'from tools.station_trial import run; r,_=run(); print("Virtual station",r["ack"],"observations",r["targets"],"targets")'

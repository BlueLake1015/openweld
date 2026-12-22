#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Local review environment only. No driver, controller install or firmware download.
set -euo pipefail
cd "$(dirname "$0")/.."
dest=${REVIEW_ENV:-"$PWD/build/review-env"}
python3.12 -m venv "$dest"
source "$dest/bin/activate"
python -m pip install -r tools/review-py312.txt
python -m pip install --no-deps -e .
python -m pip check
bash tools/build_station.sh

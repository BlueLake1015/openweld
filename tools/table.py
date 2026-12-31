"""Small helpers for reading and writing CSV files."""

# SPDX-License-Identifier: Apache-2.0
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def write(path, headers, rows):
    with path.open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(headers)
        w.writerows(rows)

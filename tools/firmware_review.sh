#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Cross-build twice without flashing or packaging binaries.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${PICO_SDK_PATH:?Set PICO_SDK_PATH to an existing SDK checkout}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export SOURCE_DATE_EPOCH=1700000000
echo "target,bytes,sha256"
for n in a b; do
  for project in recorder latch pattern supervisor_bench; do
    dest=$tmp/$n/$project
    cmake -S firmware/"$project" -B "$dest" -DCMAKE_BUILD_TYPE=Release >&2
    cmake --build "$dest" --parallel 2 >&2
    for image in "$dest"/*.bin; do
      test -s "$image"
      if [[ $n == b ]]; then
        target=$(basename "$image")
        cmp "$image" "$tmp/a/$project/$target"
        echo "$target,$(stat -c%s "$image"),$(sha256sum "$image" | cut -d' ' -f1)"
      fi
    done
  done
done

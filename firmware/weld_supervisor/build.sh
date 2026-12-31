#!/bin/bash
# Compile the firmware for the real chip. Needs arduino-cli with the "rp2040" core
# by Earle F. Philhower. Result: build/firmware/weld_supervisor.uf2 (drag it onto the Pico).
set -e
cd "$(dirname "$0")/../.."
cli=${OPENWELD_ARDUINO_CLI:-arduino-cli}
copy=build/firmware/weld_supervisor   # a copy, because arduino-cli also compiles test/
rm -rf "$copy" && mkdir -p "$copy/src"
cp firmware/weld_supervisor/weld_supervisor.ino "$copy/"
cp firmware/weld_supervisor/src/*.{h,cpp} "$copy/src/"
$cli compile --fqbn rp2040:rp2040:rpipico --warnings all --output-dir build/firmware/out "$copy"
cp build/firmware/out/weld_supervisor.ino.uf2 build/firmware/weld_supervisor.uf2
ls -l build/firmware/weld_supervisor.uf2

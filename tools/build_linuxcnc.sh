#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build LinuxCNC 2.9.9 for the simulation, inside build/linuxcnc. Nothing is
# installed on the system and hardware access is never set up. For the real gantry
# use LinuxCNC's own installer image instead.
#
# Needs Debian or Ubuntu with the usual compilers and development libraries. The few
# extra packages are unpacked in the build folder. Takes a few minutes.
#   JOBS=8 tools/build_linuxcnc.sh
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
B=${OPENWELD_LINUXCNC:-$ROOT/build/linuxcnc}
COMMIT=633d4706483327ef946c1acb96833dae8b497d60 # tag v2.9.9
SRC=$B/src-2.9.9 S=$B/sysroot LIB=$B/sysroot/usr/lib/x86_64-linux-gnu
JOBS=${JOBS:-$(($(nproc) / 2 + 1))}
mkdir -p "$B/debs" "$S" "$B/stub" "$B/comp" "$B/run"

if [ ! -d "$SRC" ]; then
    git clone -q --depth 1 --branch v2.9.9 https://github.com/LinuxCNC/linuxcnc.git "$SRC"
fi
[ "$(git -C "$SRC" rev-parse HEAD)" = "$COMMIT" ] || { echo "unexpected LinuxCNC revision"; exit 1; }

echo "Unpacking build tools"
(cd "$B/debs" && ls ./*.deb >/dev/null 2>&1 || (cd "$B/debs" && apt-get download \
    tcl8.6-dev tk8.6-dev tk8.6 yapps2 python3-yapps intltool bwidget tclx8.4 python3-tk tk8.6-blt2.5))
for d in "$B"/debs/*.deb; do dpkg -x "$d" "$S"; done
rm -f "$LIB/libtk8.6.a" "$LIB/libtcl8.6.a" # use the system's shared libraries

cat > "$B/stub/a2x" <<'STUB'
#!/bin/bash
# Stand-in for the manual page tool: writes an empty page.
while [ $# -gt 1 ]; do [ "$1" = --destination-dir ] && dir=$2; shift; done
touch "$dir/$(basename "$1" .adoc)"
STUB
chmod +x "$B/stub/a2x"
cat > "$B/env.sh" <<ENV
export PATH=$B/stub:$S/usr/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export PYTHONPATH=$S/usr/lib/python3/dist-packages:$S/usr/lib/python3.12:$S/usr/lib/python3.12/lib-dynload
export LD_LIBRARY_PATH=$LIB:$S/usr/lib
export CPPFLAGS="-I$S/usr/include/tcl8.6 -I$S/usr/include"
export LDFLAGS="-L$LIB"
export OW_TCL="$SRC/tcl $S/usr/share/tcltk $S/usr/lib/tcltk"
unset VIRTUAL_ENV PYTHONHOME
ENV
rm -f "$B/run.sh"

(
    set +u
    . "$B/env.sh"
    cd "$SRC/src"
    echo "Configuring, log in $B/configure.log"
    { ./autogen.sh && ./configure --with-realtime=uspace --disable-gtk --disable-gtk2 --without-libmodbus \
        --disable-check-runtime-deps --disable-nls --with-python=/usr/bin/python3 \
        --with-tclConfig="$LIB/tcl8.6/tclConfig.sh" --with-tkConfig="$LIB/tk8.6/tkConfig.sh"; } > "$B/configure.log" 2>&1
    sed -i "s#^TCL_CFLAGS=.*#TCL_CFLAGS=-I$S/usr/include/tcl8.6 -DUSE_TCL_STUBS#; s#^TK_CFLAGS=.*#TK_CFLAGS=-I$S/usr/include/tcl8.6#; /^TCL_LIBS=\|^TK_LIBS=/s#=#=-L$LIB #" Makefile.inc
    echo "Building with $JOBS jobs, log in $B/make.log"
    nice make -j"$JOBS" V=0 > "$B/make.log" 2>&1
    . "$SRC/scripts/rip-environment" > /dev/null
    cp "$ROOT"/motion/linuxcnc/ow_seam.{comp,h} "$ROOT/motion/gantry/ow_axis.comp" "$B/comp/"
    cd "$B/comp"
    halcompile --install ow_seam.comp
    halcompile --install ow_axis.comp
) || { echo "Build failed. See the logs in $B"; exit 1; }

# As root, LinuxCNC would take real-time priority and open hardware ports. So it runs
# as an ordinary user, without network, separate from other instances.
cat > "$B/run.sh" <<RUN
#!/bin/bash
. $B/env.sh; . $SRC/scripts/rip-environment >/dev/null 2>&1
export TCLLIBPATH="\$OW_TCL"
unset DISPLAY
cd "\$1" && exec unshare -U --map-user=1000 --map-group=1000 -i -n -p --fork --kill-child --mount-proc \
    env HOME="\$1" USER=weld RUNTESTS=1 linuxcnc gantry.ini
RUN
chmod +x "$B/run.sh"
echo "LinuxCNC is ready. Try: openweld simulate programs/v_groove_100mm.yaml --controller linuxcnc"

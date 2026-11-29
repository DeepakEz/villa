#!/usr/bin/env bash
set -uo pipefail
W=/dev/shm/vc3d_hunt_20261130
OLD=$HOME/vesuvius/edge_repair_39_5_build
DEPS=$OLD/deps/prefix/usr
PY=$HOME/vesuvius/repro343/.venv/bin/python
SEG=fb43f412-4ee6-5092-b65b-170493102487
"$DEPS/bin/Xvfb" :91 -screen 0 2400x1100x24 -nolisten tcp > $W/xvfb91.log 2>&1 &
XVFB=$!
trap 'kill $XVFB 2>/dev/null || true' EXIT
for _ in $(seq 50); do [ -e /tmp/.X11-unix/X91 ] && break; sleep .2; done
export DISPLAY=:91 LIBGL_ALWAYS_SOFTWARE=1
cd "$W/harness"
echo "stock build, project from the stock first run:"
"$PY" gui_screens.py "$W/build/bin/VC3D" "$W/build" "$DEPS/lib/x86_64-linux-gnu" "$W/hunt/gui1/hunt_p1.vcproj" "$W/hunt/gui1" stock "$SEG"
echo "patched build, project from the patched first run:"
"$PY" gui_screens.py "$W/fix/build/bin/VC3D" "$W/fix/build" "$DEPS/lib/x86_64-linux-gnu" "$W/hunt/gui_fix/hunt_p1.vcproj" "$W/hunt/gui_fix" fix "$SEG"
echo SCREENS_DONE

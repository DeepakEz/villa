#!/usr/bin/env bash
# Usage: B=<build dir> OUT=<name> DISPNUM=<n> MODE=workflows|control bash run_gui_b.sh
set -uo pipefail
W=/dev/shm/vc3d_hunt_20261130
B=${B:-$W/build}; OUT=${OUT:-gui_b}; DISPNUM=${DISPNUM:-94}; MODE=${MODE:-workflows}
OLD=$HOME/vesuvius/edge_repair_39_5_build
DEPS=$OLD/deps/prefix/usr
PY=$HOME/vesuvius/repro343/.venv/bin/python
IF=$(ip route show default | awk '{print $5; exit}')
rx() { cat /sys/class/net/$IF/statistics/rx_bytes; }
RX0=$(rx)
VOL=$("$PY" -c "import json,sys;print(json.load(open(sys.argv[1]))['volume'])" "$OLD/fixture1447/fixture.json")
export LD_LIBRARY_PATH=$B/core:$B/reader:$DEPS/lib/x86_64-linux-gnu
echo "build $B; missing libs: $(ldd $B/bin/VC3D | grep -c 'not found'); libvc_core: $(ldd $B/bin/VC3D | grep -o "$B/core/[^ ]*" | head -1)"
"$DEPS/bin/Xvfb" :$DISPNUM -screen 0 2400x1100x24 -nolisten tcp > $W/xvfb$DISPNUM.log 2>&1 &
XVFB=$!
trap 'kill $XVFB 2>/dev/null || true' EXIT
for _ in $(seq 50); do [ -e /tmp/.X11-unix/X$DISPNUM ] && break; sleep .2; done
export DISPLAY=:$DISPNUM LIBGL_ALWAYS_SOFTWARE=1
cd "$W/harness"
if [ "$MODE" = control ]; then
  "$PY" gui_volume_id_control.py "$B/bin/VC3D" "$B" "$DEPS/lib/x86_64-linux-gnu" "$OLD/fixture1447/untrimmed.tifxyz" "$VOL" "$W/hunt/gui1/xdg_cache_home" "$W/hunt/$OUT"
else
  "$PY" gui_workflows.py "$B/bin/VC3D" "$B" "$DEPS/lib/x86_64-linux-gnu" "$OLD/fixture1447/untrimmed.tifxyz" "$VOL" "$W/hunt/$OUT" --cli-render "$W/hunt/render1447/tif_base"
fi
echo "downloaded: $(( ($(rx) - RX0) / 1048576 )) MiB"
echo HUNT_DONE

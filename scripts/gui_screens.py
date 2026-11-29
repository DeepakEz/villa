"""Reopen a finished hunt project and capture what the user sees: segment list, point collections, window.

    python gui_screens.py VC3D_BIN BUILD_DIR DEPS_LIB PROJECT WORKSPACE TAG SEGMENT_ID
WORKSPACE is the run folder whose home/xdg dirs the project was made with (cache is reused, catalog cached).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import gui_workflows as gw


def main() -> None:
    vc3d, build, deps_lib, project, workspace, tag, seg_id = sys.argv[1:8]
    build, workspace = Path(build), Path(workspace)
    env = {**os.environ,
           'LD_LIBRARY_PATH': ':'.join([str(build / 'core'), str(build / 'reader'), deps_lib]),
           'QT_QPA_PLATFORM': 'xcb', 'OMP_NUM_THREADS': '4', 'CUDA_VISIBLE_DEVICES': '-1', 'HOME': str(workspace / 'home')}
    for key in ('XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME'):
        env[key] = str(workspace / key.lower())
    out = workspace / f'screens_{tag}'
    out.mkdir(exist_ok=True)
    rec = {}
    with gw.start_gui(vc3d, out, tag, env) as gui:
        rec['open'] = gui.call('volume.open', path=str(project))
        time.sleep(3)
        rec['segments'] = gui.call('segments.list')['segments']
        rec['points'] = gui.call('points.list')['collections']
        deadline = time.monotonic() + 30
        while True:
            try:
                rec['activate'] = gui.call('segments.activate', segmentId=seg_id)
                break
            except gw.BridgeError as e:
                rec['activate_error'] = e.args[0]
                if time.monotonic() > deadline:
                    break
                time.sleep(.5)
        time.sleep(8)  # let CT tiles and the surface overlay load
        rec['state_viewers'] = [{k: v.get(k) for k in ('viewerId', 'surfName')} for v in gui.call('state.get')['viewers']]
        rec['window'] = gui.call('screenshot.capture', target='window', filePath=str(out / 'window.png'))
    (out / 'screens.json').write_text(json.dumps(rec, indent=1, default=str))
    print(json.dumps({'segments': [(s['name'], s['bound']) for s in rec['segments']],
                      'points': [(c['name'], len(c['points'])) for c in rec['points']],
                      'activate': rec.get('activate'), 'activate_error': rec.get('activate_error')}, default=str))


if __name__ == '__main__':
    main()

"""Control runs for the volume-identity finding (gui_workflows.py, gui1).

Hypothesis: a remote Open Data volume opens under the catalog id ("20250521151220") when VC3D's Open Data catalog
(XDG_CACHE_HOME/vc_reader/metadata-*.json) is already cached, and under the URL-derived id
("<name>-<fnv hash>") when it is not. Surfaces and point collections store that id at creation, so they become
unbound / unlisted when the project is reopened in the other state.

Runs, each with its own project:
  warm_create + warm_reopen   catalog cached in both sessions (expected: bound, points listed)
  warm_create + cold_reopen   project made with the catalog cached, reopened with an empty cache
  cold_create + cold_reopen2  catalog absent at creation, and still absent at reopen (cache wiped again)

    python gui_volume_id_control.py VC3D_BIN BUILD_DIR DEPS_LIB SEGMENT VOLUME_URL WARM_CACHE OUT
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import gui_workflows as gw


def env_for(out: Path, build: Path, deps_lib: str, cache: Path) -> dict:
    env = {**os.environ,
           'LD_LIBRARY_PATH': ':'.join([str(build / 'core'), str(build / 'reader'), deps_lib]),
           'QT_QPA_PLATFORM': 'xcb', 'OMP_NUM_THREADS': '4', 'CUDA_VISIBLE_DEVICES': '-1', 'HOME': str(out / 'home')}
    for key in ('XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME'):
        (out / key.lower()).mkdir(exist_ok=True)
        env[key] = str(out / key.lower())
    env['XDG_CACHE_HOME'] = str(cache)
    (out / 'home').mkdir(exist_ok=True)
    return env


def snapshot(gui, tag, name):
    st = gui.call('state.get')
    vol = st.get('volume') or {}
    segs = gui.call('segments.list')['segments']
    pts = gui.call('points.list')['collections']
    rec = {'volume_id': vol.get('id'), 'segments': [(s['name'], s['bound']) for s in segs],
           'point_collections': [(c['name'], len(c['points'])) for c in pts],
           'catalog_cached': None}
    print(f'[{tag}] {name}: {json.dumps(rec)}', flush=True)
    return rec


def main() -> None:
    vc3d, build, deps_lib, seg, volume, warm_cache, out = sys.argv[1:8]
    build, seg, warm_cache, out = Path(build), Path(seg), Path(warm_cache), Path(out)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    seg_id = json.loads((seg / 'meta.json').read_text())['uuid']
    c = gw.mesh(seg)[10, 30].tolist()
    report = {}

    def cache_copy(name):
        d = out / f'cache_{name}'
        if warm_cache.exists():
            shutil.copytree(warm_cache, d)
        return d

    def cold(name):
        d = out / f'cache_{name}'
        d.mkdir()
        return d

    def create(tag, cache, proj):
        env = env_for(out, build, deps_lib, cache)
        report[tag] = {'catalog_cached_at_start': bool(list((cache / 'vc_reader').glob('metadata-*.json')))
                       if (cache / 'vc_reader').exists() else False}
        with gw.start_gui(vc3d, out, tag, env) as gui:
            gui.call('project.create', path=str(proj), name=tag, volume=volume)
            gui.call('volume.open', path=str(proj))
            report[tag]['after_open'] = snapshot(gui, tag, 'after_open')
            gui.call_wait('objects.import', kind='surface', path=str(seg), bind={'scale': 1})
            gui.call('points.add_collection', name=f'{tag}-points')
            gui.call('points.commit', collection=f'{tag}-points', points=[dict(x=c[0], y=c[1], z=c[2])])
            import time; time.sleep(2)  # noqa: E702
            report[tag]['end'] = snapshot(gui, tag, 'end')

    def reopen(tag, cache, proj):
        env = env_for(out, build, deps_lib, cache)
        report[tag] = {'catalog_cached_at_start': bool(list((cache / 'vc_reader').glob('metadata-*.json')))
                       if (cache / 'vc_reader').exists() else False}
        with gw.start_gui(vc3d, out, tag, env) as gui:
            gui.call('volume.open', path=str(proj))
            report[tag]['after_open'] = snapshot(gui, tag, 'after_open')

    pw, pc = out / 'warm.vcproj', out / 'cold.vcproj'
    create('warm_create', cache_copy('w1'), pw)
    reopen('warm_reopen', cache_copy('w2'), pw)
    reopen('cold_reopen', cold('c1'), pw)
    create('cold_create', cold('c2'), pc)
    reopen('cold_reopen2', cold('c3'), pc)
    (out / 'control.json').write_text(json.dumps(report, indent=1, default=str))
    print('CONTROL_DONE', flush=True)


if __name__ == '__main__':
    main()

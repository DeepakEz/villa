"""GUI workflow hunt: one VC3D session of ordinary edits through the agent bridge, then reopen and check persistence.

Session 1 (project P1, public PHerc 1447 surface on the remote 8.64 um volume):
  import -> export unchanged -> rename -> tags -> point collection edits (add, commit, update, remove, rename,
  metadata) -> GUI render (compared with the CLI render of the same surface) -> SLIM flatten -> crop to bounds
  -> Save As P2 -> delete the flattened segment.
Session 2 reopens P2 and Session 3 reopens P1 (Save As shares stores), and both re-check everything.

Every step is recorded (result or bridge error) in workflows.json; nothing aborts the run except a failed start.

    python gui_workflows.py VC3D_BIN BUILD_DIR DEPS_LIB SEGMENT VOLUME_URL OUT [--cli-render DIR]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import time
import traceback
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import tifffile

LOG: list[dict] = []


class BridgeError(Exception):
    pass


class Bridge:
    def __init__(self, connection):
        self.stream = connection.makefile('rwb')
        self.sequence = 0

    def call(self, method, **params):
        self.sequence += 1
        self.stream.write((json.dumps(dict(jsonrpc='2.0', id=self.sequence, method=method, params=params)) + '\n').encode())
        self.stream.flush()
        for line in self.stream:
            result = json.loads(line)
            if result.get('id') == self.sequence:
                if 'error' in result:
                    raise BridgeError(result['error'])
                return result['result']
        raise BridgeError('VC3D closed the bridge')

    def wait(self, job, timeout=600):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            info = self.call('job.status', jobId=job)
            if info['state'] not in ('queued', 'running', 'pending'):
                return info
            time.sleep(.25)
        raise TimeoutError(f'job {job} did not finish')

    def call_wait(self, method, **params):
        res = self.call(method, **params)
        if isinstance(res, dict) and res.get('jobId'):
            res = {'launch': res, 'job': self.wait(res['jobId'])}
        return res


@contextmanager
def start_gui(binary, workspace: Path, tag: str, env: dict):
    name = f'vc3d-hunt-{os.getpid()}-{tag}'
    with (workspace / f'{tag}.log').open('w') as log:
        p = subprocess.Popen([str(binary), '-qwindowgeometry', '2300x1050+0+0', '--agent-bridge-name', name],
                             cwd=workspace, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            with socket.socket(socket.AF_UNIX) as conn:
                conn.settimeout(120)
                deadline = time.monotonic() + 60
                while True:
                    try:
                        conn.connect(f'/tmp/{name}')
                        break
                    except (FileNotFoundError, ConnectionRefusedError):
                        if p.poll() is not None or time.monotonic() >= deadline:
                            raise RuntimeError(f'VC3D did not start; see {tag}.log')
                        time.sleep(.2)
                bridge = Bridge(conn)
                try:
                    yield bridge
                finally:
                    bridge.stream.close()
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
            LOG.append({'session': tag, 'exit_code': p.returncode})


def step(session: str, name: str, fn):
    t0 = time.time()
    rec = {'session': session, 'step': name}
    try:
        rec['result'] = fn()
        rec['ok'] = True
    except BridgeError as e:
        rec['ok'] = False
        rec['bridge_error'] = e.args[0]
    except Exception as e:  # noqa: BLE001
        rec['ok'] = False
        rec['error'] = repr(e)
        rec['trace'] = traceback.format_exc()[-1500:]
    rec['seconds'] = round(time.time() - t0, 2)
    LOG.append(rec)
    shown = json.dumps(rec.get('result') if rec['ok'] else rec.get('bridge_error') or rec.get('error'), default=str)
    print(f"[{session}] {'OK ' if rec['ok'] else 'ERR'} {name} ({rec['seconds']}s): {shown[:400]}", flush=True)
    return rec.get('result') if rec['ok'] else None


def mesh(path: Path) -> np.ndarray:
    return np.stack([tifffile.imread(path / f'{c}.tif') for c in 'xyz'], -1)


def tifs(folder: Path) -> np.ndarray:
    files = sorted(folder.rglob('*.tif'))
    return np.stack([tifffile.imread(p) for p in files]) if files else np.zeros((0,))


def main() -> None:
    ap = argparse.ArgumentParser()
    for a in ('vc3d', 'build', 'deps_lib', 'segment', 'volume', 'out'):
        ap.add_argument(a)
    ap.add_argument('--cli-render')
    args = ap.parse_args()
    out = Path(args.out)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    build = Path(args.build)
    env = {**os.environ,
           'LD_LIBRARY_PATH': ':'.join([str(build / 'core'), str(build / 'reader'), args.deps_lib]),
           'QT_QPA_PLATFORM': 'xcb', 'OMP_NUM_THREADS': '4', 'CUDA_VISIBLE_DEVICES': '-1', 'HOME': str(out / 'home')}
    for key in ('XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME'):
        (out / key.lower()).mkdir()
        env[key] = str(out / key.lower())
    (out / 'home').mkdir()
    seg = Path(args.segment)
    seg_id = json.loads((seg / 'meta.json').read_text())['uuid']
    source = mesh(seg)
    p1, p2 = out / 'hunt_p1.vcproj', out / 'hunt_p2.vcproj'
    S = {}

    def export_mesh(gui, uuid, name):
        dest = out / name
        res = gui.call_wait('objects.export', uuid=uuid, path=str(dest))
        m = mesh(dest)
        return {'res': res, 'shape': list(m.shape), 'equal_source': bool(m.shape == source.shape and np.array_equal(m, source)),
                'valid': int((m[..., 0] != -1).sum())}

    with start_gui(args.vc3d, out, 's1', env) as gui:
        s = 's1'
        step(s, 'project.create', lambda: gui.call('project.create', path=str(p1), name='hunt', volume=args.volume))
        step(s, 'volume.open', lambda: gui.call('volume.open', path=str(p1)))
        step(s, 'objects.import', lambda: gui.call_wait('objects.import', kind='surface', path=str(seg), bind={'scale': 1}))
        step(s, 'segments.activate', lambda: gui.call('segments.activate', segmentId=seg_id))
        step(s, 'export.pristine', lambda: export_mesh(gui, seg_id, 'e_pristine'))
        step(s, 'segments.rename', lambda: gui.call('segments.rename', segmentId=seg_id, newName='hunt renamed'))
        step(s, 'tags.approved', lambda: gui.call('tags.set', segmentId=seg_id, tag='approved', enabled=True))
        step(s, 'tags.inspect_on', lambda: gui.call('tags.set', segmentId=seg_id, tag='inspect', enabled=True))
        step(s, 'tags.inspect_off', lambda: gui.call('tags.set', segmentId=seg_id, tag='inspect', enabled=False))
        S['list_after_tags'] = step(s, 'segments.list', lambda: gui.call('segments.list'))

        c = source[10, 30].tolist()
        pts = [dict(x=c[0] + d, y=c[1], z=c[2]) for d in (0.0, 5.0, 10.0)]
        step(s, 'points.add_collection', lambda: gui.call('points.add_collection', name='hunt-A'))
        step(s, 'points.commit', lambda: gui.call('points.commit', collection='hunt-A', points=pts))
        listed = step(s, 'points.list', lambda: gui.call('points.list', collection='hunt-A'))
        S['points_listed'] = listed
        try:
            col = listed['collections'][0] if 'collections' in listed else listed
            ids = [p['id'] for p in col['points']]
            cid = col['id']
        except Exception:  # noqa: BLE001
            ids, cid = [], None
        if len(ids) == 3:
            step(s, 'points.update_point', lambda: gui.call('points.update_point', collectionId=cid, pointId=ids[1],
                                                            position=dict(x=c[0] + 7.5, y=c[1] + 1, z=c[2])))
            step(s, 'points.remove_point', lambda: gui.call('points.remove_point', collectionId=cid, pointId=ids[2]))
        step(s, 'points.rename_collection', lambda: gui.call('points.rename_collection', collection='hunt-A', newName='hunt-B'))
        step(s, 'points.set_metadata', lambda: gui.call('points.set_collection_metadata', collection='hunt-B',
                                                        absoluteWindingNumber=True))
        S['points_after_edits'] = step(s, 'points.list_after', lambda: gui.call('points.list', collection='hunt-B'))

        def gui_render():
            dest = out / 'gui_render'
            res = gui.call_wait('render.tifxyz', segmentId=seg_id, outputFormat='tif_stack', outputDir=str(dest),
                                numSlices=5, scale=1, groupIdx=0)
            got = tifs(dest)
            rec = {'res': res, 'shape': list(got.shape), 'files': sorted(str(p.relative_to(dest)) for p in dest.rglob('*'))[:12]}
            if args.cli_render:
                want = tifs(Path(args.cli_render))
                rec['cli_shape'] = list(want.shape)
                if got.shape == want.shape:
                    d = got.astype(int) != want.astype(int)
                    rec['n_diff_vs_cli'] = int(d.sum())
            return rec
        step(s, 'render.tifxyz', gui_render)

        def flatten():
            before = {x['id'] for x in gui.call('segments.list')['segments']}
            res = gui.call_wait('flatten.slim', segmentId=seg_id, outputName='hunt flat')
            after = gui.call('segments.list')['segments']
            new = [x for x in after if x['id'] not in before]
            rec = {'res': res, 'new_segments': new}
            if len(new) == 1:
                S['flat_id'] = new[0]['id']
                rec['export'] = export_mesh(gui, new[0]['id'], 'e_flat')
            return rec
        step(s, 'flatten.slim', flatten)
        step(s, 'segment.crop_bounds', lambda: gui.call('segment.crop_bounds', segmentId=seg_id))
        step(s, 'export.after_crop', lambda: export_mesh(gui, seg_id, 'e_after_crop'))
        step(s, 'project.save_as', lambda: gui.call('project.save_as', path=str(p2)))
        S['state_after_save_as'] = step(s, 'state.project', lambda: gui.call('state.get').get('project'))
        if 'flat_id' in S:
            step(s, 'segments.delete_flat', lambda: gui.call('segments.delete', segmentId=S['flat_id'], confirm=True))
        S['list_end_s1'] = step(s, 'segments.list_end', lambda: gui.call('segments.list'))
        S['points_end_s1'] = step(s, 'points.list_end', lambda: gui.call('points.list'))

    for tag, proj in (('s2_reopen_p2', p2), ('s3_reopen_p1', p1)):
        with start_gui(args.vc3d, out, tag, env) as gui:
            step(tag, 'volume.open', lambda: gui.call('volume.open', path=str(proj)))
            S[f'list_{tag}'] = step(tag, 'segments.list', lambda: gui.call('segments.list'))
            S[f'points_{tag}'] = step(tag, 'points.list', lambda: gui.call('points.list'))
            step(tag, 'export.reopened', lambda: export_mesh(gui, seg_id, f'e_{tag}'))

    (out / 'workflows.json').write_text(json.dumps({'log': LOG, 'snapshots': S}, indent=1, default=str))
    errs = [r for r in LOG if r.get('ok') is False]
    print(f'\nGUI_WORKFLOWS_DONE: {sum(1 for r in LOG if "step" in r)} steps, {len(errs)} errors', flush=True)


if __name__ == '__main__':
    main()

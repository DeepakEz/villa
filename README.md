# Evidence for the Open Data scan naming fix (VolumePkg loads the catalog before naming a public scan)

VC3D sessions driven through its agent bridge (`--agent-bridge-name`), headless (Xvfb, Mesa software rendering), on Villa `main` (`8184e8c`) and on the same tree with the fix. Both builds were made the same way; only `VolumePkg.hpp`/`VolumePkg.cpp` differ.

| File | What it shows |
| --- | --- |
| `main_reopened.png`, `this_pr_reopened.png` | The project from a first-run session, reopened and its surface activated. On `main` the surface cannot be opened and the surface view stays empty; with the fix it is shown with its saved point. |
| `results/session_main.json`, `results/session_this_pr.json` | The first-run session (import, rename, tags, point edits, GUI render, SLIM, Save As, delete) and two reopens. On `main`, Save As fails and the reopened surface is listed `bound: false` with no point collections. |
| `results/control_main.json`, `results/control_this_pr.json` | The same project steps with the catalog cached or not when the project was made and when it was reopened. |
| `results/reopen_main.json`, `results/reopen_this_pr.json` | The reopen behind the screenshots, including the activation error on `main`. |
| `scripts/` | The drivers: `gui_workflows.py` (session), `gui_volume_id_control.py` (cache-state controls), `gui_screens.py` (reopen and screenshot), and their run scripts. |

The surface is the 24 × 64 crop of a public PHerc 1447 mesh from the evidence of ScrollPrize/villa#2766:
<https://github.com/DeepakEz/villa/tree/cba19b7beac1a681d6678d5c8a80c27da662d81f/fixture1447>.
The scan is the public `PHerc1447/volumes/20250521151220-8.640um-1.2m-116keV-masked.zarr`.

"Catalog cached" means `$XDG_CACHE_HOME/vc_reader/metadata-*.json` (the Open Data catalog VC3D passes to `VolumePkg::open`) was present when VC3D started. Each session has its own `XDG_*` directories.

Code and verification were AI-assisted.

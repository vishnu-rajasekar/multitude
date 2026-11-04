"""Do saved projects still rebuild to the same geometry?

v1.0.1 changes how masses are stored and adds new kinds of edit. Old projects must rebuild exactly
as before. This script rebuilds every option of every saved project (data/projects, local only)
from its recipe and edits, and records the option id and geometry hash it gets.

  uv run python scripts/saved_projects.py --write   record the hashes the current code gives
  uv run python scripts/saved_projects.py --check   rebuild and compare with the record

The record is local (evals/.saved_project_hashes.json, not in git) because the projects are.
An option that failed to rebuild is recorded with its error, and must fail the same way.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from multitude import edits as edits_mod  # noqa: E402
from multitude import service  # noqa: E402
from multitude.contracts import Project  # noqa: E402

RECORD = ROOT / "evals" / ".saved_project_hashes.json"


def rebuild_all() -> dict[str, str]:
    out: dict[str, str] = {}
    sites: dict[str, object] = {}
    for f in sorted(service.PROJECTS_DIR.glob("prj-*.json")):
        try:
            p = Project.model_validate_json(f.read_text())
        except Exception as err:  # noqa: BLE001 - an unreadable file is a result too
            out[f.stem] = f"unreadable: {type(err).__name__}"
            continue
        for oid, opt in p.options.items():
            key = f"{p.id}/{oid}"
            try:
                if p.site_bbl not in sites:
                    sites[p.site_bbl] = service.site_polygon(p.site_bbl)
                parent = p.options.get(opt.parent_id) if opt.parent_id else None
                again = edits_mod.compose(p.site_bbl, sites[p.site_bbl], p.brief, p.zoning,
                                          opt.params, opt.edits, opt.locks, parent,
                                          opt.base_masses, opt.base_curves)
                out[key] = f"{again.id} {again.geometry_hash}"
            except Exception as err:  # noqa: BLE001
                out[key] = f"error: {type(err).__name__}: {err}"[:200]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    t0 = time.perf_counter()
    now = rebuild_all()
    secs = time.perf_counter() - t0
    if a.write:
        RECORD.write_text(json.dumps(now, indent=0, sort_keys=True))
        errs = sum(v.startswith(("error", "unreadable")) for v in now.values())
        print(f"recorded {len(now)} options ({errs} that fail to rebuild) in {secs:.0f} s")
        return 0
    if not RECORD.exists():
        print("no record of saved projects; skipped (run with --write on a known-good commit)")
        return 0
    before = json.loads(RECORD.read_text())
    changed = sorted(k for k in before if now.get(k) != before[k])
    if changed:
        print(f"FAIL {len(changed)} of {len(before)} saved options rebuild differently:")
        for k in changed[:20]:
            print(f"  {k}: {before[k]} -> {now.get(k)}")
        return 1
    print(f"saved projects: {len(before)} options rebuild exactly as recorded ({secs:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

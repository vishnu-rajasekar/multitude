"""Version discipline: a study module's code must not change while its version stays the same.

Since review round 8 the cached results do not depend on this: each study's key includes a
fingerprint of the code it runs (backend/multitude/codeprint.py). This check keeps the
human-readable versions honest, for the records and the decision sheet.

Results are reused when their inputs and the adapter version are unchanged. If the method
changes but the version does not, old results stay "current" although new code would give a
different answer (review rounds 5 and 7 found this twice). This check fingerprints each
module's code (its syntax tree without docstrings, so comments, docstrings and formatting do
not count) and fails when the fingerprint changed but the version string did not.

  uv run python scripts/check_versions.py            # check
  uv run python scripts/check_versions.py --update   # record after bumping a version
"""

import ast
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "backend" / "multitude"
RECORD = ROOT / "scripts" / "versions.json"
MODULES = {  # module file -> the constant that names its method version
    "metrics.py": "ADAPTER_VERSION", "solar.py": "ADAPTER_VERSION",
    "facade_sun.py": None, "strategies.py": ("ADAPTER_VERSION", "RULES_VERSION"),
    "structure.py": "ADAPTER_VERSION", "performance.py": "ADAPTER_VERSION",
    "daylight.py": "ADAPTER_VERSION", "energy.py": "ADAPTER_VERSION", "windows.py": None,
    "envelope.py": "ENVELOPE_VERSION", "en17037.py": "ENVIEW_VERSION",
    "zoning.py": "ADAPTER_VERSION", "climate.py": "ADAPTER_VERSION", "grammar.py": "METHOD_VERSION",
    "verbs.py": "VERBS_VERSION", "fill.py": "FILL_VERSION", "edits.py": "EDITS_VERSION",
    "geometry.py": None,
}
# Modules without their own version are counted under the versions of the studies that use them.
SHARED = {"facade_sun.py": "solar.py", "geometry.py": "metrics.py", "windows.py": "daylight.py"}


def fingerprint(src: str) -> str:
    tree = ast.parse(src)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) \
                and isinstance(getattr(body[0], "value", None), ast.Constant) \
                and isinstance(body[0].value.value, str):
            node.body = body[1:] or [ast.Pass()]
    return hashlib.sha256(ast.dump(tree).encode()).hexdigest()[:16]


def version_of(src: str, const) -> str:
    """One version constant, or several joined (strategies: adapter and rules, as at runtime)."""
    if isinstance(const, tuple):
        return "+".join(version_of(src, c) for c in const)
    m = re.search(rf'^{const}\s*=\s*f?"([^"]+)"', src, re.M)  # f-strings too
    return m.group(1) if m else "?"


def current() -> dict:
    out = {}
    for name, const in MODULES.items():
        src = (PKG / name).read_text()
        owner = SHARED.get(name, name)
        ver = version_of((PKG / owner).read_text(), MODULES[owner]) if const is None \
            else version_of(src, const)
        out[name] = {"fingerprint": fingerprint(src), "version": ver}
    return out


def main() -> int:
    now = current()
    if "--update" in sys.argv or not RECORD.exists():
        RECORD.write_text(json.dumps(now, indent=1) + "\n")
        print("recorded", RECORD.relative_to(ROOT))
        return 0
    old = json.loads(RECORD.read_text())
    bad = [f"{n}: code changed but {SHARED.get(n, n)} still says {now[n]['version']}"
           for n in now if n in old and now[n]["fingerprint"] != old[n]["fingerprint"]
           and now[n]["version"] == old[n]["version"]]
    for line in bad:
        print("VERSION NOT BUMPED:", line)
    if bad:
        print("Bump the version, then run: uv run python scripts/check_versions.py --update")
        return 1
    if now != old:
        RECORD.write_text(json.dumps(now, indent=1) + "\n")  # versions bumped: record them
    print("versions ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Fingerprints of the code each study runs, so cached results go stale when that code changes.

A study's result is reused when the hash of its inputs is unchanged. Adapter versions are part of
that hash, but versions are bumped by hand and were forgotten twice (review rounds 5 and 7). This
adds the code itself: each study's key includes a fingerprint of the modules it runs, taken from
their syntax trees without docstrings, so comments, docstrings and formatting do not count but
any real change does (review round 8 also found shared modules missing from the version check).
"""

from __future__ import annotations

import ast
import hashlib
from functools import cache
from pathlib import Path

PKG = Path(__file__).resolve().parent

# The modules whose code decides each study's result.
STUDY_CODE = {
    "metrics": ("metrics.py", "geometry.py", "zoning.py", "graph.py", "solid.py"),
    "solar": ("solar.py", "facade_sun.py", "geometry.py", "graph.py"),
    "strategies": ("strategies.py", "climate.py", "solar.py", "graph.py"),
    "structure": ("structure.py", "geometry.py", "graph.py"),
    "performance": ("performance.py", "daylight.py", "energy.py", "climate.py", "geometry.py",
                    "graph.py", "windows.py", "envelope.py", "en17037.py", "solar.py"),
}


def fingerprint(src: str) -> str:
    tree = ast.parse(src)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (isinstance(body, list) and body and isinstance(body[0], ast.Expr)
                and isinstance(getattr(body[0], "value", None), ast.Constant)
                and isinstance(body[0].value.value, str)):
            node.body = body[1:] or [ast.Pass()]
    return hashlib.sha256(ast.dump(tree).encode()).hexdigest()[:16]


@cache
def of_file(name: str) -> str:
    return fingerprint((PKG / name).read_text())


def of_study(study: str) -> str:
    return hashlib.sha256("|".join(of_file(n) for n in STUDY_CODE[study]).encode()).hexdigest()[:16]

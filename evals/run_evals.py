"""Multitude evals: measured quality, tracked over time.

Tests say "correct or not". Evals measure "how good, and is it getting better". Each eval
reports numbers plus a pass/fail against a declared threshold. Results are written to
evals/report.md and appended to evals/history.jsonl with the git commit, so changes over
time are visible.

  uv run python evals/run_evals.py
"""

from __future__ import annotations

import json
import random
import statistics
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pvlib
from shapely.geometry import box
from shapely.ops import unary_union

from multitude import performance, service
from multitude.contracts import Brief, DesignParams, Edit
from multitude.edits import compose
from multitude.geometry import polygons, to_polygon
from multitude.grammar import generate
from multitude.metrics import run_metrics
from multitude.sites import candidates, context_buildings, site_polygon
from multitude.solar import TZ, run_solar, shadow, sun_position

HERE = Path(__file__).resolve().parent
performance.TARGET_ROOMS = 12  # these evals measure other things; the study still has to run
SITES = [c.bbl for c in candidates()]
LAT, LON = 40.6563, -73.8748
results: list[dict] = []


def record(eid, name, measure, value, threshold, ok, detail=""):
    results.append(
        {
            "id": eid,
            "name": name,
            "measure": measure,
            "value": value,
            "threshold": threshold,
            "pass": bool(ok),
            "detail": detail,
        }
    )
    print(f"{'PASS' if ok else 'FAIL'}  {eid} {name}: {measure} = {value} (threshold {threshold})")


def random_params(rng: random.Random) -> DesignParams:
    fam = rng.choice(["court", "bars"])
    return DesignParams(
        family=fam,
        floors=rng.randint(2, 10),
        depth_m=rng.choice([8.0, 9.0, 10.0, 12.0, 14.0, 16.0]),
        edge_offset_m=rng.choice([0.0, 0.0, 1.5, 3.0]),
        passage_sides=rng.choice([[], ["N"], ["E"], ["S"], ["W"], ["N", "S"], ["E", "W"]]),
        passage_width_m=rng.choice([4.0, 6.0, 8.0]),
        step_sides=rng.choice([[], ["N"], ["S"], ["N", "S"]]),
        step_floors=rng.randint(1, 3),
        bar_axis=rng.choice(["east_west", "north_south", "site_long"]),
        connector=rng.random() < 0.4,
    )


# ---------------------------------------------------------------- E1 metric controls
def e1():
    cases = 0
    worst = 0.0
    from multitude.contracts import DesignOption, Mass
    from multitude.geometry import to_rings

    for w, d, f in [(10, 10, 3), (5, 20, 7), (12.5, 3.3, 1), (30, 30, 12)]:
        site = box(0, 0, 40, 40)
        opt = DesignOption(
            id="e",
            site_bbl="e",
            family="bars",
            params=DesignParams(family="bars"),
            method_version="e",
            trace=[],
            geometry_hash="e",
            generated=True,
            masses=[
                Mass(
                    id="m",
                    role="bar",
                    footprint=to_rings(box(0, 0, w, d)),
                    floors=f,
                    height_m=3 * f,
                    created_by="e",
                )
            ],
        )
        m = {x.key: x.value for x in run_metrics(opt, site, Brief(), "e").metrics}
        expected = w * d * f
        worst = max(worst, abs(m["gfa"] - expected) / expected)
        cases += 1
    record(
        "E1",
        "GFA on hand-computed boxes",
        "max relative error",
        f"{worst:.2e}",
        "< 1e-6",
        worst < 1e-6,
        f"{cases} cases",
    )


# ---------------------------------------------------------------- E2/E3 solar
def e2():
    times = [
        datetime(2026, 1, 1, 5, 0, tzinfo=TZ) + timedelta(days=d, hours=h)
        for d in range(0, 365, 3)
        for h in range(0, 16)
    ]
    ref = pvlib.solarposition.get_solarposition(
        pd.DatetimeIndex(times), LAT, LON, method="nrel_numpy"
    )
    ea, ez = [], []
    for t, (_, r) in zip(times, ref.iterrows(), strict=True):
        if r["elevation"] <= 1:
            continue
        az, alt = sun_position(t, LAT, LON)
        ea.append(abs(alt - r["elevation"]))
        ez.append(abs((az - r["azimuth"] + 180) % 360 - 180))
    record(
        "E2",
        "Sun position vs pvlib NREL SPA",
        "max |altitude error| deg",
        round(max(ea), 4),
        "< 0.05",
        max(ea) < 0.05,
        f"{len(ea)} daylight samples; mean alt err {statistics.mean(ea):.4f}, "
        f"max az err {max(ez):.4f} deg",
    )


def e3():
    import math

    col = box(-0.05, -0.05, 0.05, 0.05)
    worst = 0.0
    for alt in range(5, 86, 5):
        s = shadow(col, 20.0, 180.0, alt)
        exp = 20.0 / math.tan(math.radians(alt))
        worst = max(worst, abs((s.bounds[3] - 0.05) - exp) / exp)
    record(
        "E3",
        "Shadow length vs trigonometry",
        "max relative error",
        f"{worst:.2e}",
        "< 1e-9",
        worst < 1e-9,
        "17 sun altitudes, 20 m column",
    )


# ---------------------------------------------------------------- E4 grammar robustness
def e4(n=240):
    rng = random.Random(42)
    gen = inside = overlap_ok = depth_ok = 0
    passages = passages_open = 0
    times = []
    for _ in range(n):
        bbl = rng.choice(SITES)
        site = site_polygon(bbl)
        p = random_params(rng)
        t = time.perf_counter()
        o = generate(bbl, site, Brief(), p)
        times.append((time.perf_counter() - t) * 1000)
        if not o.generated:
            continue
        gen += 1
        polys = [to_polygon(m.footprint) for m in o.masses]
        u = unary_union(polys)
        inside += u.difference(site).area < 0.01
        overlap_ok += sum(q.area for q in polys) - u.area < 0.05
        c = {x.key: x.assessment for x in run_metrics(o, site, Brief(), "e").checks}
        depth_ok += c.get("depth") == "pass"
        # An applied passage must open the court: no enclosed hole left in the footprint.
        if any(t.op == "open_passage" and t.applied for t in o.trace):
            passages += 1
            passages_open += sum(len(q.interiors) for q in polygons(u)) == 0
    hard = min(inside, overlap_ok, passages_open + (gen - passages)) / gen if gen else 0
    record(
        "E4",
        "Hard geometric rules on random parameters",
        "share of generated options inside lot, non-overlapping, passages open",
        round(hard, 4),
        "= 1.0",
        hard == 1.0,
        f"{n} samples, {gen} generated ({gen / n:.0%}), "
        f"depth screen pass {depth_ok / max(gen, 1):.0%}, "
        f"passages that open the court {passages_open}/{passages}, "
        f"median {statistics.median(times):.1f} ms per generation",
    )


# ---------------------------------------------------------------- E5 locks
def e5(n=120):
    rng = random.Random(7)
    tried = kept = 0
    for _ in range(n):
        bbl = rng.choice(SITES)
        site = site_polygon(bbl)
        parent = generate(bbl, site, Brief(), random_params(rng))
        if not parent.generated:
            continue
        locks = rng.sample(
            [m.id for m in parent.masses], k=min(len(parent.masses), rng.randint(1, 2))
        )
        # The child may use a different floor height: locked masses must keep theirs.
        child_brief = Brief(floor_to_floor_m=rng.choice([3.0, 3.3, 3.6]))
        child = generate(bbl, site, child_brief, random_params(rng), locks, parent)
        if not child.generated:
            continue
        tried += 1
        ok = all(
            any(
                c.id == m.id
                and c.footprint == m.footprint
                and c.floors == m.floors
                and c.height_m == m.height_m
                and c.base_m == m.base_m
                for c in child.masses
            )
            for m in parent.masses
            if m.id in locks
        )
        polys = [to_polygon(m.footprint) for m in child.masses]
        ok = ok and sum(q.area for q in polys) - unary_union(polys).area < 0.05
        kept += ok
    rate = kept / tried if tried else 0
    record(
        "E5",
        "Locks survive regeneration",
        "share of child options with every lock identical and no overlap",
        round(rate, 4),
        "= 1.0",
        rate == 1.0,
        f"{tried} parent/child pairs, random parameters, 1 to 2 locks, random floor height",
    )


# ---------------------------------------------------------------- E6 transfer across sites
def e6():
    rows = []
    for bbl in SITES:
        site = site_polygon(bbl)
        for fam in ("court", "bars"):
            ok = sum(
                generate(
                    bbl, site, Brief(), DesignParams(family=fam, depth_m=d, floors=5)
                ).generated
                for d in (8.0, 10.0, 12.0, 14.0)
            )
            rows.append(f"{bbl} {fam}: {ok}/4 depths")
    record(
        "E6",
        "Same rules on three lot shapes",
        "generation coverage (informational)",
        "see detail",
        "report only",
        True,
        "; ".join(rows)
        + ". Rules were authored with all three lots in view, so this is not a transfer test.",
    )


# ---------------------------------------------------------------- E7 explore baseline
def e7():
    out = []
    for bbl in SITES:
        p = service.create_project("eval", bbl)
        accs, divs = [], []
        for seed in (1, 2, 3):
            r = service.explore(p.id, budget=40, seed=seed)
            accs.append(r["counts"]["acceptable"])
            divs.append(len(r["shortlist"]))
        out.append(f"{bbl}: acceptable {accs}, distinct shortlist {divs}")
    record(
        "E7",
        "Random-search baseline (budget 40, seeds 1-3)",
        "acceptable options per run",
        "see detail",
        "report only",
        True,
        "; ".join(out),
    )


# ---------------------------------------------------------------- E8 staleness precision
def e8():
    bbl = SITES[1]
    p = service.create_project("eval", bbl)
    opt, _ = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10))
    cases = [
        ("avg home size", lambda b: b.avg_unit_gia_m2.__setattr__("value", 90.0), {"metrics"}),
        ("FAR cap", lambda b: b.planning_far_cap.__setattr__("value", 3.0), {"metrics"}),
        (
            "max depth 9 m",
            lambda b: b.max_floorplate_depth_m.__setattr__("value", 9.0),
            {"metrics", "strategies"},
        ),
        ("no change", lambda b: None, set()),
        ("structural system CLT", lambda b: b.__setattr__("structural_system", "clt"),
         {"structure"}),
        # Facade areas come from the stored building heights, which a brief change does not
        # alter, so strategies stay current. The geometry itself is flagged stale instead
        # (regenerate to build at the new floor height). Before 28 Oct round-2 fixes, facades
        # used the brief's floor height and strategies reran here.
        # Since 28 Oct (structure study), floor height also reruns structure: clear height
        # under the slab depends on it.
        (
            "floor to floor 3.2 m",
            lambda b: b.__setattr__("floor_to_floor_m", 3.2),
            {"metrics", "structure"},
        ),
    ]
    correct = 0
    detail = []
    for name, change, expected in cases:
        b = service.get(p.id).brief.model_copy(deep=True)
        change(b)
        info = service.update_brief(p.id, b)
        got = set(next(i for i in info if i.option_id == opt.id).rerun)
        geo = service.freshness(p.id)[opt.id]["geometry"]
        want_geo = "stale" if name.startswith("floor to floor") else "current"
        ok = got == expected and geo == want_geo
        correct += ok
        detail.append(
            f"{name}: reran {sorted(got) or 'nothing'}, geometry {geo} "
            f"(expected {sorted(expected) or 'nothing'}, geometry {want_geo})"
        )
    record(
        "E8",
        "Study graph reruns exactly what changed",
        "cases with exact rerun set",
        f"{correct}/{len(cases)}",
        f"= {len(cases)}/{len(cases)}",
        correct == len(cases),
        "; ".join(detail),
    )


# ---------------------------------------------------------------- E9 context sensitivity
def e9():
    bbl = SITES[1]
    site = site_polygon(bbl)
    ctx = context_buildings(bbl)
    opt = generate(bbl, site, Brief(), DesignParams(family="bars", floors=4))
    vals = {}
    for f in (0.8, 1.0, 1.2):
        scaled = [(p, None if h is None else h * f) for p, h in ctx]
        r = run_solar(opt, site, scaled, LAT, LON, "e", ("mar21",))
        vals[f] = next(m.value for m in r.metrics if m.key == "sun2h_mar21")
    verdicts = {f: v >= 0.5 for f, v in vals.items()}
    stable = len(set(verdicts.values())) == 1
    record(
        "E9",
        "Sun verdict under +/-20% context heights",
        "amenity verdict unchanged",
        stable,
        "report (flag if it flips)",
        True,
        ", ".join(f"x{f}: {v:.0%}" for f, v in vals.items())
        + ("" if stable else ". Verdict flips: treat the amenity check as uncertain here."),
    )


# ---------------------------------------------------------------- E12 and E13 slow references
def e12():
    """The fast daylight estimate against a strict Radiance run. The run needs Radiance installed,
    so it is made by scripts/daylight_bench.py; this reports the stored result and fails if it has
    gone out of date against the code."""
    d = json.loads((HERE / "daylight_bench.json").read_text())
    lots = [x for x in d["lots"] if "fast_vs_strong_mae" in x]
    worst = max(x["fast_vs_strong_mae"] for x in lots)
    current = d.get("fingerprint") == performance.reference_fingerprint("daylight")
    record(
        "E12",
        "Fast daylight vs strict Radiance",
        "worst lot, mean error per room (points of daylit floor)",
        round(worst * 100, 1),
        "< 7, on the current method",
        worst < 0.07 and current,
        "; ".join(f"{x['bbl']} {x['params']['family']}: {x['fast_vs_strong_mae'] * 100:.1f} pts, "
                  f"no mask {x['no_mask_vs_strong_mae'] * 100:.1f}, same verdict "
                  f"{x['pass_agree_strong']:.0%}" for x in lots),
    )


def e12c():
    """The cases E12 leaves out: ribbon, floor-to-ceiling and paired windows, and sites with no
    neighbours at all (open ground in front). Each must stay under E12's limit of 7 points.
    Threshold set before the first run (8 Nov 2026)."""
    d = json.loads((HERE / "daylight_bench.json").read_text())
    cases = d.get("extra") or []
    current = d.get("extra_fingerprint") == performance.reference_fingerprint("daylight")
    if not cases:
        record("E12c", "Fast daylight, other windows and open sites", "missing", None,
               "< 7 on every case", False, "Run scripts/daylight_bench.py --extra-only.")
        return

    def name(x):
        c = x["case"]
        return (f"{c.get('layout', 'punched')} {c.get('wwr', 0.4):.0%}"
                + (", no neighbours" if c.get("open_site") else "") + f" ({c['bbl']})")

    worst = max(x["fast_vs_strong_mae"] for x in cases)
    record(
        "E12c",
        "Fast daylight, other windows and open sites, vs strict Radiance",
        "worst case, mean error per room (points of daylit floor)",
        round(worst * 100, 1),
        "< 7 on every case, on the current method",
        worst < 0.07 and current,
        "; ".join(f"{name(x)}: {x['fast_vs_strong_mae'] * 100:.1f} pts, bias "
                  f"{x['fast_vs_strong_bias'] * 100:+.1f}, "
                  f"same verdict {x['pass_agree_strong']:.0%}" for x in cases),
    )


def e12b():
    """Window layouts and WWR: tables are calculated at steps and blended between them. The blend
    must cost no more than 1 point of daylight autonomy over Radiance's own run-to-run noise.
    Threshold set before the first run (8 Nov 2026)."""
    d = json.loads((HERE / "daylight_bench.json").read_text())
    b = d.get("blend")
    current = d.get("fingerprint") == performance.reference_fingerprint("daylight")
    if not b:
        record("E12b", "Window tables blended between WWR steps", "missing", None,
               "blend within 1 point of Radiance noise", False, "Run scripts/daylight_bench.py.")
        return
    worst = max(c["mean_abs_da"] for c in b["cases"])
    noise = b["radiance_noise_mean_abs_da"]
    record(
        "E12b",
        "Window tables blended between WWR steps",
        "worst case, mean error per point (points of daylight autonomy), against Radiance noise",
        f"{worst * 100:.1f} vs {noise * 100:.1f}",
        "blend <= noise + 1, on the current method",
        worst <= noise + 0.01 and current,
        "; ".join(f"{c['layout']} {c['wwr']:.0%}: {c['mean_abs_da'] * 100:.1f} "
                  f"(worst facing {c['worst_abs_da'] * 100:.1f})" for c in b["cases"]),
    )


def e13():
    d = json.loads((HERE / "energy_bench.json").read_text())
    current = d.get("fingerprint") == performance.reference_fingerprint("energy")
    ok = d["heating"]["mean_abs_share"] < 0.1 and d["cooling"]["mean_abs_share"] < 0.1 \
        and d["overheating"]["mean_abs_share"] < 0.2 and current
    record(
        "E13",
        "Fast energy vs EnergyPlus",
        "total error / total output on 8 rooms (heating / cooling / overheating)",
        f"{d['heating']['mean_abs_share']:.0%} / {d['cooling']['mean_abs_share']:.0%} / "
        f"{d['overheating']['mean_abs_share']:.0%}",
        "< 10% / < 10% / < 20%, on the current method",
        ok,
        f"EnergyPlus {d['ep_seconds_each']:.1f} s a room; fast {d['fast_seconds_all']:.2f} s for "
        f"all 8. Worst room: heating {d['worst_room']['heat']:.0%}, cooling "
        f"{d['worst_room']['cool']:.0%}, overheating {d['worst_room']['over']:.0%}. "
        "Open sky, no ground contact. One factor (glass at low sun angles, 0.85) was set on "
        "these same rooms.",
    )


# ---------------------------------------------------------------- E10 edits survive a rebuild
def _edit(i, kind, targets, **params):
    return Edit(id=f"eval-{i}", kind=kind, targets=targets, params=params)


def e10():
    """The designer's complaint: regenerating threw the verbs away. Every edit must stay listed
    after a recipe change, and nearly all must still apply; the rest must say why not."""

    kept = applied = total = same = rebuilds = 0
    for bbl in SITES:
        p = service.create_project("eval", bbl)
        base = DesignParams(family="court", floors=5, depth_m=10)
        a, _ = service.generate_option(p.id, base, defer=True)
        if not a.generated:
            continue
        ids = [m.id for m in a.masses]
        edits = [
            _edit(1, "verb", ids[:1], verb="notch", corner="NE", storeys=2),
            _edit(2, "verb", ids[1:2], verb="carve", side="S", depth=3.0, storeys=1),
            _edit(3, "move", ids[2:3], dx=1.0, dy=0.0),
            _edit(4, "storeys", ids[3:4], floors=3),
        ]
        changes = [{"floors": 4}, {"floors": 6}, {"floors": 3}, {"depth_m": 9.0},
                   {"depth_m": 11.0}]
        for ch in changes:
            prm = base.model_copy(update=ch)
            o, _ = service.generate_option(p.id, prm, [], a.id, edits, defer=True)
            again = compose(bbl, site_polygon(bbl), p.brief, p.zoning, prm, edits, [], a)
            same += o.geometry_hash == again.geometry_hash
            rebuilds += 1
            log = [t for t in o.trace if t.op.startswith("edit:")]
            kept += len(o.edits) == len(edits)
            total += len(log)
            applied += sum(t.applied for t in log)
        service.update_brief(p.id, p.brief.model_copy(update={"floor_to_floor_m": 3.3}))
        o, _ = service.generate_option(p.id, base, [], a.id, edits, defer=True)
        again = compose(bbl, site_polygon(bbl), service.get(p.id).brief, p.zoning, base, edits, [],
                        a)
        same += o.geometry_hash == again.geometry_hash
        log = [t for t in o.trace if t.op.startswith("edit:")]
        kept += len(o.edits) == len(edits)
        total += len(log)
        applied += sum(t.applied for t in log)
        rebuilds += 1
    share = applied / total if total else 0
    ok = kept == rebuilds and same == rebuilds and share >= 0.9
    record(
        "E10",
        "Edits survive a change of recipe or floor height",
        "edits still applying after a rebuild",
        f"{share:.0%}",
        ">= 90%, all listed, same every time",
        ok,
        f"{rebuilds} rebuilds on {len(SITES)} lots (storeys, depth, floor height); {applied} of "
        f"{total} edits applied; the edit list kept in {kept} of {rebuilds}; same geometry on "
        f"repeat in {same} of {rebuilds}. Any edit not applied says why in the trace.",
    )


# ---------------------------------------------------------------- E11 a small edit is quick
def e11(n=15):
    """A small edit used to wait for every study. Time what the designer actually waits for."""
    import statistics
    from functools import partial

    p = service.create_project("eval", SITES[0])
    base = DesignParams(family="court", floors=5, depth_m=10)
    a, _ = service.generate_option(p.id, base)
    wing = a.masses[0].id

    def timed(fn):
        t = time.perf_counter()
        out = fn()
        return (time.perf_counter() - t) * 1000, out

    shown, quick, full, preview = a, [], [], []
    for i in range(n):
        e = _edit(100 + i, "move", [wing], dx=0.25 * (i + 1))
        took, (next_shown, _) = timed(partial(service.add_edit, p.id, shown.id, e, defer=True))
        quick.append(took)
        prm = base.model_copy(update={"floors": 3 + i % 3})
        preview.append(timed(partial(service.preview_option, p.id, prm, [], a.id, []))[0])
        full.append(timed(partial(service.ensure_studies, p.id, next_shown.id))[0])
        shown = next_shown
    med = statistics.median
    ok = med(quick) < 250 and med(preview) < 150
    record(
        "E11",
        "A small edit does not wait for the slow studies",
        "median wait for an edit",
        f"{med(quick):.0f} ms",
        "< 250 ms (slider preview < 150 ms)",
        ok,
        f"{n} moves on a court option: edit {med(quick):.0f} ms, slider preview "
        f"{med(preview):.0f} ms; the studies that follow take {med(full):.0f} ms more, in the "
        "background. Before this split the designer waited for all of it.",
    )


def main():
    service.PROJECTS_DIR = HERE / ".eval_projects"  # keep eval projects out of data/
    t0 = time.perf_counter()
    for fn in (e1, e2, e3, e4, e5, e6, e7, e8, e9, e10, e11, e12, e12b, e12c, e13):
        try:
            fn()
        except Exception as e:  # an eval that crashes is a failure, not a skip
            record(fn.__name__.upper(), "crashed", "exception", repr(e), "-", False)
    sha = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=HERE
    ).stdout.strip()
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    with open(HERE / "history.jsonl", "a") as fh:
        fh.write(json.dumps({"commit": sha, "utc": stamp, "results": results}) + "\n")
    lines = [
        f"# Eval report\n\nCommit `{sha}` · {stamp} · {time.perf_counter() - t0:.0f} s\n",
        "| ID | Eval | Measure | Value | Threshold | Result |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r['id']} | {r['name']} | {r['measure']} | {r['value']} | "
            f"{r['threshold']} | {'pass' if r['pass'] else '**FAIL**'} |"
        )
    lines.append("\n## Details\n")
    lines += [f"- **{r['id']}** {r['detail']}" for r in results if r["detail"]]
    (HERE / "report.md").write_text("\n".join(lines) + "\n")
    failed = [r["id"] for r in results if not r["pass"]]
    print(
        f"\n{len(results) - len(failed)}/{len(results)} evals pass"
        + (f"; FAILED: {failed}" if failed else "")
    )
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()

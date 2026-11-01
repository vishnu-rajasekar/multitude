"""Multitude client for Rhino 8 (Python 3, ScriptEditor / RunPythonScript).

Fetches a design option from the Multitude API and bakes it as Rhino geometry:
  Multitude::Site                 lot boundary curve
  Multitude::Context              existing buildings (extrusions)
  Multitude::Option <id>          generated masses (extrusions), named by stable mass id
  Multitude::Option <id>::Locked  masses the designer locked

No geometry is computed here. Rhino only draws what the backend returns, so Rhino and the web
app can never disagree. Units: the payload is in metres (EPSG:32118 minus a local origin).
If the Rhino document is not in metres, geometry is scaled and a note is printed.

Usage inside Rhino:
  1. Start the API:  uv run uvicorn multitude.api:app --port 8000
  2. Run this script. Set PROJECT and OPTION below, or leave them empty to take the most
     recent project and its selected option.
"""

import json
import urllib.request

import scriptcontext
import System

import Rhino

API = "http://127.0.0.1:8000/api"
PROJECT = ""
OPTION = ""
BAKED_TAG = "multitude.baked"  # marks an object as made by a bake, so a later bake may replace it
BAKE_CONTEXT = True


def _get(path):
    with urllib.request.urlopen(API + path, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def _layer(doc, path, color):
    idx = doc.Layers.FindByFullPath(path, -1)
    if idx >= 0:
        return idx
    parent_id = System.Guid.Empty
    if "::" in path:
        parent_path = path.rsplit("::", 1)[0]
        parent_id = doc.Layers[_layer(doc, parent_path, color)].Id
    layer = Rhino.DocObjects.Layer()
    layer.Name = path.rsplit("::", 1)[-1]
    layer.Color = color
    layer.ParentLayerId = parent_id
    return doc.Layers.Add(layer)


def _clear_layer(doc, idx):
    """Remove what an earlier bake made and nothing else; return how many others stay. Masses from
    older versions carry only multitude.option, so that counts as ours too."""
    kept = 0
    for obj in doc.Objects.FindByLayer(doc.Layers[idx]) or []:
        if obj.Attributes.GetUserString(BAKED_TAG) is None and \
                obj.Attributes.GetUserString("multitude.option") is None:
            kept += 1
        else:
            doc.Objects.Delete(obj, True)
    return kept


def _curve(ring, scale):
    pts = [Rhino.Geometry.Point3d(x * scale, y * scale, 0) for x, y in ring]
    return Rhino.Geometry.PolylineCurve(pts)


def _extrusion(rings, base, height, scale):
    """Closed solid for a footprint. Holes (courtyards) are kept as inner loops."""
    crv = _curve(rings[0], scale)
    if crv.ClosedCurveOrientation(Rhino.Geometry.Vector3d.ZAxis) == \
            Rhino.Geometry.CurveOrientation.Clockwise:
        crv.Reverse()
    if len(rings) == 1:
        geom = Rhino.Geometry.Extrusion.Create(crv, height * scale, True)
    else:
        loops = [crv] + [_curve(r, scale) for r in rings[1:]]
        faces = Rhino.Geometry.Brep.CreatePlanarBreps(loops, 0.001 * scale)
        if not faces or len(faces) != 1:
            return None
        path = Rhino.Geometry.LineCurve(Rhino.Geometry.Point3d(0, 0, 0),
                                        Rhino.Geometry.Point3d(0, 0, height * scale))
        geom = faces[0].Faces[0].CreateExtrusion(path, True)
    if geom is None:
        return None
    if base:
        geom.Translate(0, 0, base * scale)
    return geom


def _add(doc, geom, attrs):
    if isinstance(geom, Rhino.Geometry.Extrusion):
        return doc.Objects.AddExtrusion(geom, attrs)
    return doc.Objects.AddBrep(geom, attrs)


def bake(payload, doc):
    """Bake a payload from GET /api/projects/{pid}/options/{oid}/rhino. Returns a summary."""
    to_doc = Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Meters, doc.ModelUnitSystem)
    oid = payload["option"]["id"]
    black = System.Drawing.Color.Black
    grey = System.Drawing.Color.FromArgb(200, 200, 200)
    dark = System.Drawing.Color.FromArgb(70, 70, 70)
    undo = doc.BeginUndoRecord("Multitude bake " + oid)  # covers clearing the old bake too
    try:
        return _bake(payload, doc, to_doc, oid, black, grey, dark)
    finally:
        doc.EndUndoRecord(undo)


def _bake(payload, doc, to_doc, oid, black, grey, dark):
    l_site = _layer(doc, "Multitude::Site", black)
    l_ctx = _layer(doc, "Multitude::Context", grey)
    l_opt = _layer(doc, "Multitude::Option " + oid, black)
    l_lock = _layer(doc, "Multitude::Option " + oid + "::Locked", dark)
    kept = sum(_clear_layer(doc, idx) for idx in (l_site, l_opt, l_lock))

    attrs = Rhino.DocObjects.ObjectAttributes()
    attrs.LayerIndex = l_site
    attrs.Name = "site " + payload["option"]["site_bbl"]
    attrs.SetUserString(BAKED_TAG, oid)
    doc.Objects.AddCurve(_curve(payload["site"][0], to_doc), attrs)

    n_mass = 0
    for m in payload["masses"]:
        ext = _extrusion(m["footprint"], m["base_m"], m["height_m"], to_doc)
        if ext is None:
            print("Could not extrude " + m["id"])
            continue
        a = Rhino.DocObjects.ObjectAttributes()
        a.LayerIndex = l_lock if m["locked"] else l_opt
        a.Name = m["id"]
        a.SetUserString(BAKED_TAG, oid)
        a.SetUserString("multitude.option", oid)
        a.SetUserString("multitude.mass", m["id"])
        a.SetUserString("multitude.floors", str(m["floors"]))
        a.SetUserString("multitude.locked", str(m["locked"]))
        _add(doc, ext, a)
        n_mass += 1

    n_ctx = 0
    n_assumed = 0
    if BAKE_CONTEXT and doc.Layers[l_ctx].IsValid:
        kept += _clear_layer(doc, l_ctx)
        for c in payload["context"]:
            # Unknown height: the same assumption as the studies, and marked as one.
            known = c["height_m"] is not None
            height = c["height_m"] if known else payload["unknown_height_m"]
            ext = _extrusion(c["footprint"], 0.0, height, to_doc)
            if ext is not None:
                a = Rhino.DocObjects.ObjectAttributes()
                a.LayerIndex = l_ctx
                a.SetUserString(BAKED_TAG, oid)
                if not known:
                    a.SetUserString("multitude.height_assumed", "true")
                    n_assumed += 1
                _add(doc, ext, a)
                n_ctx += 1
    doc.Views.Redraw()
    note = "" if to_doc == 1.0 else " (scaled from metres by %g)" % to_doc
    assumed_m = payload["unknown_height_m"]
    heights = " (%d at an assumed %g m)" % (n_assumed, assumed_m) if n_assumed else ""
    left = "; %d other objects on these layers left alone" % kept if kept else ""
    return "Baked %s: %d masses, %d context buildings%s%s%s" % (
        oid, n_mass, n_ctx, heights, note, left)


def main(doc):
    pid, oid = PROJECT, OPTION
    if not pid:
        projects = _get("/projects")
        if not projects:
            raise RuntimeError("No saved Multitude projects. Generate an option in the app first.")
        pid = projects[0]["id"]
    if not oid:
        oid = _get("/projects/" + pid)["project"]["selected"]
    print(bake(_get("/projects/%s/options/%s/rhino" % (pid, oid)), doc))


if __name__ == "__main__":
    main(globals().get("__rhino_doc__") or scriptcontext.doc)

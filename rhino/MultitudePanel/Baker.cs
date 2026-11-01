using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Net.Http;
using System.Text.Json;
using Rhino;
using Rhino.DocObjects;
using Rhino.Geometry;

namespace MultitudeRhino;

/// <summary>
/// Draws a Multitude option in Rhino from GET /api/projects/{pid}/options/{oid}/rhino.
/// Same layers and user text as rhino/multitude_rhino.py. No geometry is computed here.
/// </summary>
public static class Baker
{
    /// <summary>Marks an object as made by a bake, so a later bake may replace it.</summary>
    private const string BakedTag = "multitude.baked";

    public static JsonElement Fetch(string pid, string oid)
    {
        using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(30) };
        var url = $"{MultitudePlugIn.BaseUrl}/api/projects/{Uri.EscapeDataString(pid)}/options/{Uri.EscapeDataString(oid)}/rhino";
        var text = http.GetStringAsync(url).GetAwaiter().GetResult();
        return JsonDocument.Parse(text).RootElement.Clone();
    }

    public static string Bake(RhinoDoc doc, JsonElement payload)
    {
        var scale = RhinoMath.UnitScale(UnitSystem.Meters, doc.ModelUnitSystem);
        var option = payload.GetProperty("option");
        var oid = option.GetProperty("id").GetString()!;
        // One undo record for the whole bake, including removing the previous bake.
        var undo = doc.BeginUndoRecord("Multitude bake " + oid);
        try
        {
            var site = Layer(doc, "Multitude::Site", Color.Black);
            var ctx = Layer(doc, "Multitude::Context", Color.FromArgb(200, 200, 200));
            var opt = Layer(doc, "Multitude::Option " + oid, Color.Black);
            var locked = Layer(doc, $"Multitude::Option {oid}::Locked", Color.FromArgb(70, 70, 70));
            var kept = 0;
            foreach (var idx in new[] { site, opt, locked, ctx }) kept += Clear(doc, idx);

            var sa = new ObjectAttributes { LayerIndex = site, Name = "site " + option.GetProperty("site_bbl").GetString() };
            sa.SetUserString(BakedTag, oid);
            doc.Objects.AddCurve(Curve(payload.GetProperty("site")[0], scale), sa);

            var masses = 0;
            foreach (var m in payload.GetProperty("masses").EnumerateArray())
            {
                var isLocked = m.GetProperty("locked").GetBoolean();
                var ext = Extrude(m.GetProperty("footprint"), m.GetProperty("base_m").GetDouble(),
                    m.GetProperty("height_m").GetDouble(), scale);
                if (ext is null) continue;
                var id = m.GetProperty("id").GetString()!;
                var a = new ObjectAttributes { LayerIndex = isLocked ? locked : opt, Name = id };
                a.SetUserString(BakedTag, oid);
                a.SetUserString("multitude.option", oid);
                a.SetUserString("multitude.mass", id);
                a.SetUserString("multitude.floors", m.GetProperty("floors").GetInt32().ToString());
                a.SetUserString("multitude.locked", isLocked.ToString());
                Add(doc, ext, a);
                masses++;
            }

            var context = 0;
            var assumed = 0;
            var unknownHeight = payload.GetProperty("unknown_height_m").GetDouble();
            foreach (var c in payload.GetProperty("context").EnumerateArray())
            {
                var h = c.GetProperty("height_m");
                var isKnown = h.ValueKind != JsonValueKind.Null;
                // Unknown height: the same assumption as the studies, and marked as one.
                var ext = Extrude(c.GetProperty("footprint"), 0, isKnown ? h.GetDouble() : unknownHeight, scale);
                if (ext is null) continue;
                var a = new ObjectAttributes { LayerIndex = ctx };
                a.SetUserString(BakedTag, oid);
                if (!isKnown) { a.SetUserString("multitude.height_assumed", "true"); assumed++; }
                Add(doc, ext, a);
                context++;
            }
            doc.Views.Redraw();
            var note = Math.Abs(scale - 1.0) < 1e-12 ? "" : $" (scaled from metres by {scale:g})";
            var heights = assumed > 0 ? $" ({assumed} at an assumed {unknownHeight:g} m)" : "";
            var left = kept > 0 ? $"; {kept} other objects on these layers left alone" : "";
            return $"Baked {oid}: {masses} masses, {context} context buildings{heights}{note}{left}";
        }
        finally
        {
            doc.EndUndoRecord(undo);
        }
    }

    private static int Layer(RhinoDoc doc, string path, Color color)
    {
        var idx = doc.Layers.FindByFullPath(path, -1);
        if (idx >= 0) return idx;
        var parent = Guid.Empty;
        var cut = path.LastIndexOf("::", StringComparison.Ordinal);
        if (cut > 0) parent = doc.Layers[Layer(doc, path[..cut], color)].Id;
        var name = cut > 0 ? path[(cut + 2)..] : path;
        return doc.Layers.Add(new Rhino.DocObjects.Layer { Name = name, Color = color, ParentLayerId = parent });
    }

    /// <summary>Removes what an earlier bake made and nothing else; returns how many others stay.
    /// Masses from older versions carry only multitude.option, so that counts as ours too.</summary>
    private static int Clear(RhinoDoc doc, int layerIndex)
    {
        var kept = 0;
        foreach (var o in doc.Objects.FindByLayer(doc.Layers[layerIndex]) ?? Array.Empty<RhinoObject>())
        {
            if (o.Attributes.GetUserString(BakedTag) is not null
                || o.Attributes.GetUserString("multitude.option") is not null) doc.Objects.Delete(o, true);
            else kept++;
        }
        return kept;
    }

    private static PolylineCurve Curve(JsonElement ring, double scale)
    {
        var pts = ring.EnumerateArray()
            .Select(p => new Point3d(p[0].GetDouble() * scale, p[1].GetDouble() * scale, 0));
        return new PolylineCurve(pts);
    }

    private static void Add(RhinoDoc doc, GeometryBase g, ObjectAttributes a)
    {
        if (g is Extrusion e) doc.Objects.AddExtrusion(e, a);
        else if (g is Brep b) doc.Objects.AddBrep(b, a);
    }

    /// <summary>
    /// Closed solid for a footprint (exterior plus any holes) from baseM up by heightM.
    /// Without holes this is a light Extrusion; with holes (courtyards) a planar face with inner
    /// loops is extruded into a closed Brep, so the hole is kept.
    /// </summary>
    private static GeometryBase? Extrude(JsonElement rings, double baseM, double heightM, double scale)
    {
        var outer = Curve(rings[0], scale);
        if (outer.ClosedCurveOrientation(Vector3d.ZAxis) == CurveOrientation.Clockwise) outer.Reverse();
        var lift = Transform.Translation(0, 0, baseM * scale);
        if (rings.GetArrayLength() == 1)
        {
            var ext = Extrusion.Create(outer, heightM * scale, true);
            if (ext is not null && baseM != 0) ext.Transform(lift);
            return ext;
        }
        var loops = new List<Curve> { outer };
        for (var i = 1; i < rings.GetArrayLength(); i++) loops.Add(Curve(rings[i], scale));
        var faces = Brep.CreatePlanarBreps(loops, RhinoMath.ZeroTolerance + 0.001 * scale);
        if (faces is null || faces.Length != 1) return null;
        var path = new LineCurve(Point3d.Origin, new Point3d(0, 0, heightM * scale));
        var solid = faces[0].Faces[0].CreateExtrusion(path, true);
        if (solid is null) return null;
        if (baseM != 0) solid.Transform(lift);
        return solid;
    }
}

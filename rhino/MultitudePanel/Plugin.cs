using System;
using System.Runtime.InteropServices;
using Rhino;
using Rhino.Commands;
using Rhino.PlugIns;
using Rhino.UI;

[assembly: Guid("4c1a2df9-66b6-471c-bb0b-809d9e4b475e")]
[assembly: PlugInDescription(DescriptionType.Address, "")]
[assembly: PlugInDescription(DescriptionType.Organization, "Multitude")]
[assembly: PlugInDescription(DescriptionType.WebSite, "")]

namespace MultitudeRhino;

/// <summary>Registers the Multitude dockable panel. All geometry comes from the Multitude API.</summary>
public class MultitudePlugIn : PlugIn
{
    public MultitudePlugIn() { Instance = this; }

    public static MultitudePlugIn? Instance { get; private set; }

    /// <summary>Base URL of the Multitude app and API. Override with the MULTITUDE_URL environment variable.</summary>
    public static string BaseUrl =>
        Environment.GetEnvironmentVariable("MULTITUDE_URL")?.TrimEnd('/') ?? "http://127.0.0.1:8000";

    public override PlugInLoadTime LoadTime => PlugInLoadTime.AtStartup;

    protected override LoadReturnCode OnLoad(ref string errorMessage)
    {
        Panels.RegisterPanel(this, typeof(MultitudePanel), "Multitude", PanelIcon());
        return LoadReturnCode.Success;
    }

    /// <summary>The logo for the panel. A missing or unreadable icon must never stop the plug-in.</summary>
    private static System.Drawing.Icon? PanelIcon()
    {
        try
        {
            using var stream = typeof(MultitudePlugIn).Assembly
                .GetManifestResourceStream("Multitude.Resources.multitude.ico");
            return stream is null ? null : new System.Drawing.Icon(stream);
        }
        catch (Exception e)
        {
            RhinoApp.WriteLine($"Multitude: no panel icon ({e.Message})");
            return null;
        }
    }
}

/// <summary>Opens the Multitude panel.</summary>
public class MultitudeCommand : Command
{
    public override string EnglishName => "Multitude";

    protected override Result RunCommand(RhinoDoc doc, RunMode mode)
    {
        Panels.OpenPanel(typeof(MultitudePanel).GUID);
        return Result.Success;
    }
}

/// <summary>Bakes an option without the panel: MultitudeBake, then type the project and option ids.</summary>
public class MultitudeBakeCommand : Command
{
    public override string EnglishName => "MultitudeBake";

    protected override Result RunCommand(RhinoDoc doc, RunMode mode)
    {
        var pid = string.Empty;
        var oid = string.Empty;
        if (Rhino.Input.RhinoGet.GetString("Project id", false, ref pid) != Result.Success) return Result.Cancel;
        if (Rhino.Input.RhinoGet.GetString("Option id", false, ref oid) != Result.Success) return Result.Cancel;
        try
        {
            RhinoApp.WriteLine(Baker.Bake(doc, Baker.Fetch(pid, oid)));
            return Result.Success;
        }
        catch (Exception e)
        {
            RhinoApp.WriteLine($"Multitude: {e.Message}");
            return Result.Failure;
        }
    }
}

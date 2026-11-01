# Multitude in Rhino 8

Two ways in. Both draw only what the Multitude API returns; Rhino never computes geometry.

## 1. Dockable panel (C# plugin)

The panel hosts the same React app as the browser (`?host=rhino`). "Bake to Rhino" in the app
navigates to `multitude://bake?pid=..&oid=..`; the panel intercepts that, fetches the option from
the API and creates extrusions.

```sh
cd rhino/MultitudePanel && dotnet build -c Release
# -> bin/Release/net7.0/Multitude.rhp
```

In Rhino 8: drag `Multitude.rhp` onto the window (or PluginManager > Install), then run the
`Multitude` command to open the panel. Start the API first:
`uv run uvicorn multitude.api:app --port 8000`. Set `MULTITUDE_URL` to use another address, and give the
server the same host name in `MULTITUDE_ALLOWED_HOSTS`: it only answers this machine's pages otherwise.

Baking again replaces what an earlier bake made and nothing else: anything you draw on the Multitude
layers stays, and the message says how many such objects were left alone. Objects baked before this rule
existed can't be told apart, so old site and context objects stay too; delete them by hand once.
Neighbours with no known height are baked at the height the studies assume (12 m) and carry the user text
`multitude.height_assumed`.

Built against the RhinoCommon, Rhino.UI and Eto in `/Applications/Rhino 8.app` (Rhino 8.15,
.NET 7). Override with `dotnet build -p:RhinoResources=<path>` on another machine.

The panel and Plugin Manager icon is `Resources/multitude.ico`, built into the plug-in. To change it, edit
`docs/brand/multitude-mark.svg` and run `uv run --with pillow python scripts/build_logo.py`, then rebuild.

Commands: `Multitude` (open panel), `MultitudeBake` (bake by project and option id).

Verified on 28 Oct 2026 in Rhino 8.15 (macOS): plugin loads, panel connects, the app generates an
option inside the panel, and Bake creates 6 closed extrusions plus 31 context buildings.
Not yet tested on Windows (WebView2).

## 2. Python script

`multitude_rhino.py` for the ScriptEditor. Same layers and user text. Useful without the plugin.

## Layers and data

`Multitude::Site`, `Multitude::Context`, `Multitude::Option <id>`, `Multitude::Option <id>::Locked`.
Each mass carries user text `multitude.option`, `multitude.mass`, `multitude.floors`,
`multitude.locked`. Units are metres in a local frame (EPSG:32118 minus the origin in the payload);
the document unit scale is applied if the model is not in metres.

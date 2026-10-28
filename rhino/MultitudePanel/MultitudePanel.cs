using System;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Web;
using Eto.Drawing;
using Eto.Forms;
using Rhino;

namespace MultitudeRhino;

/// <summary>
/// Dockable panel that hosts the Multitude web app (the same React app as the browser).
/// The app asks Rhino to act by navigating to multitude://action?args. This panel intercepts
/// that navigation, cancels it and performs the action. Geometry is always fetched from the API.
/// </summary>
[Guid("be11d40d-730c-4814-9def-9e2704d50f9a")]
public class MultitudePanel : Panel
{
    private readonly WebView _web = new();
    private readonly Label _status = new() { Text = "Connecting to Multitude…" };
    private readonly uint _docSerial;

    public MultitudePanel(uint documentSerialNumber)
    {
        _docSerial = documentSerialNumber;
        _web.DocumentLoading += OnDocumentLoading;
        var retry = new Button { Text = "Retry" };
        retry.Click += (_, _) => Connect();
        Content = new TableLayout
        {
            Rows =
            {
                new TableRow(new TableCell(_web, true)) { ScaleHeight = true },
                new TableLayout(new TableRow(new TableCell(_status, true), retry)) { Padding = new Padding(6, 4) },
            },
        };
        Connect();
    }

    private void Connect()
    {
        _status.Text = "Connecting to " + MultitudePlugIn.BaseUrl;
        Task.Run(async () =>
        {
            try
            {
                using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(3) };
                await http.GetStringAsync(MultitudePlugIn.BaseUrl + "/api/health");
                Application.Instance.AsyncInvoke(() =>
                {
                    _web.Url = new Uri(MultitudePlugIn.BaseUrl + "/?host=rhino");
                    _status.Text = "Connected · " + MultitudePlugIn.BaseUrl;
                });
            }
            catch (Exception)
            {
                Application.Instance.AsyncInvoke(() => _status.Text =
                    "Multitude API not running. Start it with: uv run uvicorn multitude.api:app --port 8000");
            }
        });
    }

    private void OnDocumentLoading(object? sender, WebViewLoadingEventArgs e)
    {
        if (e.Uri is null || e.Uri.Scheme != "multitude") return;
        e.Cancel = true;
        var q = HttpUtility.ParseQueryString(e.Uri.Query);
        var action = e.Uri.Host;
        if (action != "bake") { _status.Text = "Unknown request: " + action; return; }
        var pid = q["pid"] ?? "";
        var oid = q["oid"] ?? "";
        _status.Text = $"Baking {oid}…";
        // Bake into the document this panel belongs to, captured now, not whichever document
        // happens to be active when the download finishes.
        var serial = _docSerial != 0 ? _docSerial : RhinoDoc.ActiveDoc?.RuntimeSerialNumber ?? 0;
        Task.Run(() =>
        {
            try
            {
                var payload = Baker.Fetch(pid, oid);
                RhinoApp.InvokeOnUiThread(new Action(() =>
                {
                    var doc = RhinoDoc.FromRuntimeSerialNumber(serial);
                    var msg = doc is null ? "The Rhino document was closed; nothing baked" : Baker.Bake(doc, payload);
                    RhinoApp.WriteLine("Multitude: " + msg);
                    _status.Text = msg;
                }));
            }
            catch (Exception ex)
            {
                Application.Instance.AsyncInvoke(() => _status.Text = "Bake failed: " + ex.Message);
            }
        });
    }
}

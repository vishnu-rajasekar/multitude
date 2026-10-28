// Bridge to a host application (the Rhino dockable panel).
//
// The Rhino plugin loads this same app with ?host=rhino. To ask Rhino to do something, the app
// navigates to a multitude:// URL; the C# panel intercepts that navigation, cancels it and acts.
// That works with Eto's WebView on both Windows (WebView2) and macOS (WKWebView), so no
// platform-specific script injection is needed. Geometry always comes from the API: the
// message only says which project and option to bake.

export const rhinoHost = new URLSearchParams(window.location.search).get('host') === 'rhino'

export function sendToHost(action: 'bake' | 'select', args: Record<string, string>) {
  const q = new URLSearchParams(args).toString()
  window.location.href = `multitude://${action}?${q}`
}

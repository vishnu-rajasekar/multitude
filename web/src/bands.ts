// The default colours for every heatmap in the app: ten bands from navy (low) to cream (high), read
// off the reference image the user gave on 8 Nov 2026. Banded rather than smooth, so a colour can be
// matched to the legend by eye.
export const BANDS = ['#2e4a98', '#4870b1', '#5694c5', '#69b4d0', '#77c2d1', '#9ad6cf', '#cdeccc', '#ebfbcc', '#fdfdd1', '#feffe4']
/** Which band a value falls in, from its position f between the scale's low (0) and high (1). */
export const band = (f: number) => Math.min(BANDS.length - 1, Math.max(0, Math.floor(Math.max(0, Math.min(1, f)) * BANDS.length)))
/** Text on a band: white on the dark half, ink on the light half. */
export const inkOn = (f: number) => (band(f) < 5 ? '#ffffff' : '#16161a')
export const bandRgb = (f: number): [number, number, number] => {
  const h = BANDS[band(f)]
  return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]
}

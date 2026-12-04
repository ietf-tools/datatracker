// WCAG 2.x contrast ratio helpers. Colors are opaque hex strings (#rgb or #rrggbb).

const channel = (value: number): number => {
  const c = value / 255
  if (c <= 0.03928) {
    return c / 12.92
  }
  return ((c + 0.055) / 1.055) ** 2.4
}

export const parseHex = (hex: string): [number, number, number] => {
  let h = hex.replace('#', '')
  if (h.length === 3) {
    h = h.split('').map((c) => c + c).join('')
  }
  if (!/^[0-9a-f]{6}$/i.test(h)) {
    throw new Error(`Not an opaque hex color: ${hex}`)
  }
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)]
}

export const luminance = (hex: string): number => {
  const [r, g, b] = parseHex(hex)
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
}

export const contrastRatio = (foreground: string, background: string): number => {
  const a = luminance(foreground)
  const b = luminance(background)
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
}

/** Flattens a translucent #rrggbbaa (or #rgba) color over an opaque background into an opaque hex. */
export const flatten = (translucent: string, background: string): string => {
  let h = translucent.replace('#', '')
  if (h.length === 4) {
    h = h.split('').map((c) => c + c).join('')
  }
  if (h.length !== 8) {
    return translucent
  }
  const alpha = parseInt(h.slice(6, 8), 16) / 255
  const fg = parseHex(`#${h.slice(0, 6)}`)
  const bg = parseHex(background)
  const mixed = fg.map((c, i) => Math.round(c * alpha + bg[i]! * (1 - alpha)))
  return `#${mixed.map((c) => c.toString(16).padStart(2, '0')).join('')}`
}

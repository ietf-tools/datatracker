// Hex color helpers. They do not depend on any accessibility standard.

import { zip } from 'es-toolkit'

const HEX_RADIX = 16
const MAX_CHANNEL_VALUE = 255
const HEX_DIGITS_PER_CHANNEL = 2
const HEX_DIGITS_RGB = 6
const HEX_DIGITS_SHORT_RGB = 3
const HEX_DIGITS_SHORT_RGBA = 4
const HEX_DIGITS_RGBA = 8

/** Exactly the six hex digits of an opaque rrggbb color. */
const RGB_HEX_DIGITS_PATTERN = new RegExp(`^[0-9a-f]{${HEX_DIGITS_RGB}}$`, 'i')

export type Rgb = [number, number, number]

/** Parses two hex digits of `digits`, starting at `start`, into a channel value (0 to 255). */
const parseHexChannel = (digits: string, start: number): number =>
  parseInt(digits.slice(start, start + HEX_DIGITS_PER_CHANNEL), HEX_RADIX)

/** Expands #rgb and #rgba to #rrggbb and #rrggbbaa. */
const expandShortHex = (digits: string): string =>
  digits.split('').map((c) => c + c).join('')

/** Parses #rgb or #rrggbb. Throws for a color with an alpha channel. */
export const parseOpaqueHex = (hex: string): Rgb => {
  let digits = hex.replace('#', '')
  if (digits.length === HEX_DIGITS_SHORT_RGB) {
    digits = expandShortHex(digits)
  }
  if (!RGB_HEX_DIGITS_PATTERN.test(digits)) {
    throw new Error(`Not an opaque hex color: ${hex}`)
  }
  return [parseHexChannel(digits, 0), parseHexChannel(digits, HEX_DIGITS_PER_CHANNEL), parseHexChannel(digits, 2 * HEX_DIGITS_PER_CHANNEL)]
}

/** Composites a translucent #rrggbbaa (or #rgba) color over an opaque background and returns an opaque hex color. */
export const flattenAlphaOverBackground = (translucent: string, background: string): string => {
  let digits = translucent.replace('#', '')
  if (digits.length === HEX_DIGITS_SHORT_RGBA) {
    digits = expandShortHex(digits)
  }
  if (digits.length !== HEX_DIGITS_RGBA) {
    return translucent
  }
  const alpha = parseHexChannel(digits, HEX_DIGITS_RGB) / MAX_CHANNEL_VALUE
  const foreground = parseOpaqueHex(`#${digits.slice(0, HEX_DIGITS_RGB)}`)
  const backdrop = parseOpaqueHex(background)
  const mixed = zip(foreground, backdrop).map(([channel, backdropChannel]) => Math.round(channel * alpha + backdropChannel * (1 - alpha)))
  return `#${mixed.map((channel) => channel.toString(HEX_RADIX).padStart(HEX_DIGITS_PER_CHANNEL, '0')).join('')}`
}

/** The largest value of one 8-bit color channel. */
export { MAX_CHANNEL_VALUE }

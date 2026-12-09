// The WCAG 2.x contrast ratio method (relative luminance, success criteria 1.4.3 and 1.4.11). WCAG 3
// contrast (APCA) uses a different method and different thresholds, so this folder is the part to
// replace on a move to it. Other code calls meetsContrastRequirement in design/contrastRequirement.ts.
import { MAX_CHANNEL_VALUE, parseOpaqueHex } from '../color.ts'

// Constants of the WCAG 2.x relative luminance and contrast ratio definitions.
const SRGB_LINEAR_THRESHOLD = 0.03928
const SRGB_LINEAR_DIVISOR = 12.92
const SRGB_GAMMA_OFFSET = 0.055
const SRGB_GAMMA_SCALE = 1.055
const SRGB_GAMMA_EXPONENT = 2.4
const LUMINANCE_WEIGHT_RED = 0.2126
const LUMINANCE_WEIGHT_GREEN = 0.7152
const LUMINANCE_WEIGHT_BLUE = 0.0722
const CONTRAST_FLARE = 0.05

/** Converts one 8-bit sRGB channel value to its linear-light value. */
const linearizeSrgbChannel = (value: number): number => {
  const fraction = value / MAX_CHANNEL_VALUE
  if (fraction <= SRGB_LINEAR_THRESHOLD) {
    return fraction / SRGB_LINEAR_DIVISOR
  }
  return ((fraction + SRGB_GAMMA_OFFSET) / SRGB_GAMMA_SCALE) ** SRGB_GAMMA_EXPONENT
}

export const wcag2RelativeLuminance = (hex: string): number => {
  const [red, green, blue] = parseOpaqueHex(hex)
  return (
    LUMINANCE_WEIGHT_RED * linearizeSrgbChannel(red) +
    LUMINANCE_WEIGHT_GREEN * linearizeSrgbChannel(green) +
    LUMINANCE_WEIGHT_BLUE * linearizeSrgbChannel(blue)
  )
}

export const wcag2ContrastRatio = (foregroundHex: string, backgroundHex: string): number => {
  const foregroundLuminance = wcag2RelativeLuminance(foregroundHex)
  const backgroundLuminance = wcag2RelativeLuminance(backgroundHex)
  return (
    (Math.max(foregroundLuminance, backgroundLuminance) + CONTRAST_FLARE) /
    (Math.min(foregroundLuminance, backgroundLuminance) + CONTRAST_FLARE)
  )
}

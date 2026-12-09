// The contrast check that the rest of the code uses. It names the kind of content and does not name
// a method. The WCAG 2.x implementation is in design/wcag2/. A move to WCAG 3 contrast (APCA) changes
// this file and that folder, and does not change the token table.
import { WCAG2_NON_TEXT_CONTRAST_RATIO_MIN, WCAG2_TEXT_CONTRAST_RATIO_MIN } from './wcag2/thresholds.ts'
import { wcag2ContrastRatio } from './wcag2/contrast.ts'

/** Text, or the visual parts of controls (borders, focus indicators). They have different minimums. */
export type ContrastKind = 'text' | 'non-text'

const WCAG2_MINIMUM_BY_KIND: Record<ContrastKind, number> = {
  text: WCAG2_TEXT_CONTRAST_RATIO_MIN,
  'non-text': WCAG2_NON_TEXT_CONTRAST_RATIO_MIN
}

export const meetsContrastRequirement = (colorHex: string, backgroundHex: string, kind: ContrastKind): boolean =>
  wcag2ContrastRatio(colorHex, backgroundHex) >= WCAG2_MINIMUM_BY_KIND[kind]

/** The measured contrast, for failure messages. */
export const describeContrast = (colorHex: string, backgroundHex: string): string =>
  `${colorHex} on ${backgroundHex} = ${wcag2ContrastRatio(colorHex, backgroundHex).toFixed(2)}:1`

import { describe, expect, test } from 'vitest'
import { describeContrast, meetsContrastRequirement } from './contrastRequirement.ts'
import { contrastPairs, tokens } from './tokens.ts'

describe('design tokens meet WCAG 2.2 AA contrast', () => {
  for (const theme of ['light', 'dark'] as const) {
    for (const { color, on, kind, what } of contrastPairs) {
      test(`${theme}: ${what} (${color} on ${on}, ${kind})`, () => {
        const colorHex = tokens[theme][color]
        const backgroundHex = tokens[theme][on]
        expect(meetsContrastRequirement(colorHex, backgroundHex, kind), describeContrast(colorHex, backgroundHex)).toBe(true)
      })
    }
  }
})

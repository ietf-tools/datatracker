import { describe, expect, test } from 'vitest'
import { contrastRatio } from './contrast.ts'
import { contrastPairs, tokens } from './tokens.ts'

describe('design tokens meet WCAG 2.2 AA contrast', () => {
  for (const theme of ['light', 'dark'] as const) {
    for (const [fg, bg, minimum, description] of contrastPairs) {
      test(`${theme}: ${description} (${fg} on ${bg}) >= ${minimum}:1`, () => {
        const ratio = contrastRatio(tokens[theme][fg], tokens[theme][bg])
        expect(ratio, `${tokens[theme][fg]} on ${tokens[theme][bg]} = ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(minimum)
      })
    }
  }
})

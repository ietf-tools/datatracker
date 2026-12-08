import type { Page } from '@playwright/test'

/** WCAG contrast ratio of two CSS colors, resolved by the browser (any color syntax, with alpha over white). */
export const measureWcag2ContrastRatio = (page: Page, foreground: string, background: string): Promise<number> =>
  page.evaluate(
    ({ fg, bg }) => {
      // This function runs in the browser, so it cannot import design/wcag2/contrast.ts. The constants
      // are those of the WCAG relative luminance and contrast ratio definitions.
      const MAX_CHANNEL_VALUE = 255
      const SRGB_LINEAR_THRESHOLD = 0.03928
      const SRGB_LINEAR_DIVISOR = 12.92
      const SRGB_GAMMA_OFFSET = 0.055
      const SRGB_GAMMA_SCALE = 1.055
      const SRGB_GAMMA_EXPONENT = 2.4
      const LUMINANCE_WEIGHT_RED = 0.2126
      const LUMINANCE_WEIGHT_GREEN = 0.7152
      const LUMINANCE_WEIGHT_BLUE = 0.0722
      const CONTRAST_FLARE = 0.05
      const readPixel = (draw: (g: CanvasRenderingContext2D) => void) => {
        const canvas = document.createElement('canvas')
        canvas.width = canvas.height = 1
        const g = canvas.getContext('2d')
        if (!g) throw new Error('A canvas 2D context is not available')
        draw(g)
        const [red, green, blue] = g.getImageData(0, 0, 1, 1).data
        if (red === undefined || green === undefined || blue === undefined) throw new Error('The pixel has no color channels')
        return { red, green, blue }
      }
      const flattenOverWhite = (color: string) =>
        readPixel((g) => {
          g.fillStyle = '#ffffff'
          g.fillRect(0, 0, 1, 1)
          g.fillStyle = color
          g.fillRect(0, 0, 1, 1)
        })
      const linearizeSrgbChannel = (value: number) => {
        const c = value / MAX_CHANNEL_VALUE
        if (c <= SRGB_LINEAR_THRESHOLD) {
          return c / SRGB_LINEAR_DIVISOR
        }
        return ((c + SRGB_GAMMA_OFFSET) / SRGB_GAMMA_SCALE) ** SRGB_GAMMA_EXPONENT
      }
      const computeRelativeLuminance = (rgb: { red: number; green: number; blue: number }) =>
        LUMINANCE_WEIGHT_RED * linearizeSrgbChannel(rgb.red) + LUMINANCE_WEIGHT_GREEN * linearizeSrgbChannel(rgb.green) + LUMINANCE_WEIGHT_BLUE * linearizeSrgbChannel(rgb.blue)
      const [a, b] = [computeRelativeLuminance(flattenOverWhite(fg)), computeRelativeLuminance(flattenOverWhite(bg))]
      return (Math.max(a, b) + CONTRAST_FLARE) / (Math.min(a, b) + CONTRAST_FLARE)
    },
    { fg: foreground, bg: background }
  )

import type { Page } from '@playwright/test'

/** WCAG contrast ratio of two CSS colors, resolved by the browser (any color syntax, with alpha over white). */
export const contrastRatio = (page: Page, foreground: string, background: string): Promise<number> =>
  page.evaluate(
    ({ fg, bg }) => {
      const pixel = (draw: (g: CanvasRenderingContext2D) => void) => {
        const canvas = document.createElement('canvas')
        canvas.width = canvas.height = 1
        const g = canvas.getContext('2d')!
        draw(g)
        return g.getImageData(0, 0, 1, 1).data
      }
      const flat = (color: string) =>
        pixel((g) => {
          g.fillStyle = '#ffffff'
          g.fillRect(0, 0, 1, 1)
          g.fillStyle = color
          g.fillRect(0, 0, 1, 1)
        })
      const channel = (v: number) => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4)
      const luminance = (rgb: Uint8ClampedArray) => 0.2126 * channel(rgb[0]!) + 0.7152 * channel(rgb[1]!) + 0.0722 * channel(rgb[2]!)
      const [a, b] = [luminance(flat(fg)), luminance(flat(bg))]
      return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
    },
    { fg: foreground, bg: background }
  )

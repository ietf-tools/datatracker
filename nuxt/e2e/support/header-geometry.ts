import type { Page } from '@playwright/test'

export type Box = { x: number; y: number; w: number; h: number }
export type Geometry = Record<string, Box | null>

export const WIDTHS = [320, 400, 576, 768, 800, 960, 992, 1000, 1008, 1016, 1024, 1032, 1040, 1048, 1100, 1200, 1400]

/** Measures the Django header at the page's current viewport width. Requires a running Datatracker. */
export const measureDjango = async (page: Page, origin: string): Promise<Geometry> => {
  await page.goto(`${origin}/`, { waitUntil: 'networkidle' })
  // Dev-only content that production Django does not render.
  await page.evaluate(() => document.querySelector<HTMLElement>('.navbar-brand .text-danger')?.remove())
  return page.evaluate(() => {
    const boxOf = (el: Element) => {
      const r = el.getBoundingClientRect()
      if (!r.width) return null
      return { x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height }
    }
    const find = (selector: string) => {
      const el = Array.from(document.querySelectorAll<HTMLElement>(selector)).find((e) => e.getBoundingClientRect().width > 0)
      return el ? boxOf(el) : null
    }
    const labels = ['Groups', 'Documents', 'Meetings', 'Other', 'User']
    const links = Object.fromEntries(
      Array.from(document.querySelectorAll<HTMLElement>('.navbar-nav > .nav-item > .nav-link')).map((a, i) => [labels[i]!, boxOf(a)])
    )
    return {
      header: find('nav.navbar'),
      brand: find('.navbar-brand'),
      logo: find('.navbar-brand img'),
      ...links,
      reportBug: find('nav .d-xl-inline'),
      signIn: find('nav .btn'),
      search: find('#navbar-doc-search'),
      toggler: find('.navbar-toggler'),
      main: find('main')
    }
  })
}

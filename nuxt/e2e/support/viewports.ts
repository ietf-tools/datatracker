import { WCAG2_REFLOW_VIEWPORT_WIDTH_PX } from '../../design/wcag2/thresholds.ts'

// Viewport sizes shared by the e2e tests, in CSS px.
export const DESKTOP_VIEWPORT = { width: 1400, height: 900 }
/** Wide, but short enough that the page scrolls. */
export const DESKTOP_SHORT_VIEWPORT = { width: 1400, height: 700 }
/** Narrow enough for the mobile layout, wider than the reflow minimum. */
export const NARROW_VIEWPORT = { width: 400, height: 800 }
/** The WCAG reflow width, with a tall phone height. */
export const REFLOW_VIEWPORT = { width: WCAG2_REFLOW_VIEWPORT_WIDTH_PX, height: 800 }
/** The WCAG reflow width, with a short phone height. */
export const REFLOW_SHORT_VIEWPORT = { width: WCAG2_REFLOW_VIEWPORT_WIDTH_PX, height: 640 }

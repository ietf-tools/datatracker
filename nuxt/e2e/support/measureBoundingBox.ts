import { invariant } from 'es-toolkit'
import type { Locator } from '@playwright/test'

/** The bounding box of the locator's element, in CSS px. Fails the test when the element is not visible. */
export const measureBoundingBox = async (locator: Locator) => {
  const box = await locator.boundingBox()
  invariant(box !== null, `${String(locator)} has no bounding box, so it is not visible`)
  return box
}

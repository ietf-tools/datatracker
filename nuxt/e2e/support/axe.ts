import AxeBuilder from '@axe-core/playwright'
import type { Page } from '@playwright/test'

/** An axe run over every WCAG 2.0 to 2.2 A and AA rule. */
// package.json overrides playwright-core to the version of @playwright/test. Otherwise axe installs its
// own copy, whose Page type differs from ours and would need a type assertion.
export const createAxeBuilder = (page: Page) =>
  new AxeBuilder({ page })
    // The Nuxt DevTools overlay is not part of the site and fails some axe rules.
    .exclude('devframes-onboard')
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])

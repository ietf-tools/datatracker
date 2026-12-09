// Semantic design tokens. Base values come from Datatracker's compiled Bootstrap theme
// (design/bootstrap.json, built by scripts/derive-bootstrap.mjs). Values that fail WCAG 2.2 AA are
// overridden below with the reason. design/tokens.test.ts checks every pair in `contrastPairs`.
import bootstrap from './bootstrap.json' with { type: 'json' }
import { flattenAlphaOverBackground } from './color.ts'
import type { ContrastKind } from './contrastRequirement.ts'

type Theme = 'light' | 'dark'
const readBootstrapVariable = (theme: Theme, name: string): string => {
  const variables: Record<string, string | undefined> = bootstrap[theme]
  const value = variables[`--bs-${name}`]
  if (!value) {
    throw new Error(`Missing --bs-${name} in ${theme} theme`)
  }
  return value
}

const buildThemeTokens = (theme: Theme) => {
  const body = readBootstrapVariable(theme, 'body-bg')
  const navBg = readBootstrapVariable(theme, 'secondary-bg-subtle') // production navbar tint
  return {
    // Backgrounds
    'bg-body': body,
    // Footer, hover and highlight states
    'bg-body-alt': readBootstrapVariable(theme, 'light-bg-subtle'),
    'bg-nav': navBg,
    'bg-menu': body,
    // Primary button. White text on it MUST meet the text contrast minimum.
    'bg-primary': theme === 'light' ? readBootstrapVariable('light', 'link-hover-color') : readBootstrapVariable('light', 'primary'),
    // Sign in button (production styling)
    'bg-accent': readBootstrapVariable('light', 'warning'),

    // Text colors
    'fg-default': readBootstrapVariable(theme, 'body-color'),
    // Bootstrap's muted text is translucent. Flatten it to compute contrast.
    'fg-muted': flattenAlphaOverBackground(readBootstrapVariable(theme, 'secondary-color'), body),
    // Override (light). Bootstrap's link color fails text contrast on the footer background.
    'fg-link': theme === 'light' ? readBootstrapVariable('light', 'link-hover-color') : readBootstrapVariable('dark', 'link-color'),
    // Override. Bootstrap's danger color fails text contrast on the navbar in both themes.
    'fg-danger': theme === 'light' ? '#b02a37' : readBootstrapVariable('dark', 'danger-text-emphasis'),
    // Bootstrap's navbar link color is translucent. Flatten it to compute contrast.
    'fg-nav': flattenAlphaOverBackground(theme === 'light' ? '#000000a6' : '#ffffffa6', navBg),
    'fg-primary': '#ffffff',
    'fg-accent': '#000000',

    // Borders and outlines
    // Decorative dividers and borders (no contrast requirement)
    'edge-default': readBootstrapVariable(theme, 'border-color'),
    // Override. Bootstrap uses the decorative border color for inputs, but WCAG 1.4.11 sets a contrast
    // minimum for input boundaries.
    'edge-strong': readBootstrapVariable('light', 'gray-600'),
    'edge-menu': readBootstrapVariable('light', 'gray-600'),
    // Focus indicator. WCAG 2.4.13 sets a contrast minimum against adjacent colors.
    'edge-focus': theme === 'light' ? readBootstrapVariable('light', 'link-hover-color') : readBootstrapVariable('dark', 'link-color')
  }
}

export const tokens = { light: buildThemeTokens('light'), dark: buildThemeTokens('dark') }
export type TokenName = keyof typeof tokens.light

/**
 * Token naming. The prefix says what the token is for, and every token has one:
 * - `bg-*`: backgrounds. `bg-body` (the page), `bg-body-alt` (footer, hover and highlight states),
 *   `bg-nav` (navbar), `bg-menu` (menu panels, the same value as `bg-body` but checked separately),
 *   `bg-primary` and `bg-accent` (buttons).
 * - `fg-*`: text colors. `fg-default`, `fg-muted`, `fg-link`, `fg-danger`, and the text for a specific
 *   background (`fg-nav` on `bg-nav`, `fg-accent` on `bg-accent`, `fg-primary` on `bg-primary`).
 * - `edge-*`: borders and outlines. `edge-default`, `edge-strong`, `edge-menu` and `edge-focus` (the
 *   focus indicator). They need the non-text contrast minimum (WCAG 1.4.11, 2.4.13) against the background they sit on.
 * A contrast pair names a `color`, the background it is `on`, and the `kind` of content, which sets the
 * minimum contrast (see design/contrastRequirement.ts).
 */
interface ContrastPair {
  color: TokenName
  on: TokenName
  kind: ContrastKind
  what: string
}

/** Text on a background. */
const textPairs: ContrastPair[] = [
  { color: 'fg-default', on: 'bg-body', kind: 'text', what: 'body text' },
  { color: 'fg-default', on: 'bg-body-alt', kind: 'text', what: 'text on footer' },
  { color: 'fg-muted', on: 'bg-body', kind: 'text', what: 'muted text' },
  { color: 'fg-muted', on: 'bg-body-alt', kind: 'text', what: 'muted text on footer' },
  { color: 'fg-muted', on: 'bg-menu', kind: 'text', what: 'menu section label' },
  { color: 'fg-link', on: 'bg-body', kind: 'text', what: 'link' },
  { color: 'fg-link', on: 'bg-body-alt', kind: 'text', what: 'link on footer' },
  { color: 'fg-link', on: 'bg-menu', kind: 'text', what: 'link in menu' },
  { color: 'fg-nav', on: 'bg-nav', kind: 'text', what: 'navbar link' },
  { color: 'fg-default', on: 'bg-nav', kind: 'text', what: 'navbar brand text' },
  { color: 'fg-danger', on: 'bg-body', kind: 'text', what: 'danger text' },
  { color: 'fg-danger', on: 'bg-body-alt', kind: 'text', what: 'danger text on footer' },
  { color: 'fg-danger', on: 'bg-nav', kind: 'text', what: 'danger text on navbar' },
  { color: 'fg-accent', on: 'bg-accent', kind: 'text', what: 'Sign in button' },
  { color: 'fg-primary', on: 'bg-primary', kind: 'text', what: 'primary button' }
]

/** Borders and focus indicators against the background they sit on. */
const nonTextPairs: ContrastPair[] = [
  { color: 'edge-strong', on: 'bg-body', kind: 'non-text', what: 'input boundary' },
  { color: 'edge-menu', on: 'bg-body', kind: 'non-text', what: 'menu boundary' },
  { color: 'edge-focus', on: 'bg-body', kind: 'non-text', what: 'focus indicator' },
  { color: 'edge-focus', on: 'bg-nav', kind: 'non-text', what: 'focus indicator on navbar' },
  { color: 'edge-focus', on: 'bg-body-alt', kind: 'non-text', what: 'focus indicator on footer' }
]

export const contrastPairs: ContrastPair[] = [...textPairs, ...nonTextPairs]

const PX_PER_REM = 16
// Bootstrap's --bs-border-radius (0.375rem), the corner radius of controls and panels.
const MD_RADIUS_PX = 6
const pxToRem = (value: number) => `${value / PX_PER_REM}rem` as const

// Bootstrap's breakpoints instead of Tailwind's defaults, so the header wraps at the same
// widths as Django's. Otherwise its height changes (and the page reflows) when moving
// between Django and Nuxt pages.
export const breakpointWidthsPx = {
  sm: bootstrap.breakpointWidthsPx.sm,
  md: bootstrap.breakpointWidthsPx.md,
  lg: bootstrap.breakpointWidthsPx.lg,
  xl: bootstrap.breakpointWidthsPx.xl,
  '2xl': bootstrap.breakpointWidthsPx.xxl
}

export const renderTokensCss = (): string => {
  const renderThemeVariables = (theme: Theme) =>
    Object.entries(tokens[theme])
      .map(([name, value]) => `  --${name}: ${value};`)
      .join('\n')
  const names = Object.keys(tokens.light)
  return `/* Generated by scripts/build-tokens.ts from design/tokens.ts. Do not edit. */

@custom-variant dark (&:where([data-theme=dark], [data-theme=dark] *));

:root {
  color-scheme: light;
${renderThemeVariables('light')}
}

[data-theme='dark'] {
  color-scheme: dark;
${renderThemeVariables('dark')}
}

/* Without JavaScript there is no data-theme attribute. Follow the system preference. */
@media (prefers-color-scheme: dark) {
  :root:not([data-theme]) {
    color-scheme: dark;
${renderThemeVariables('dark')
  .split('\n')
  .map((line) => '  ' + line)
  .join('\n')}
  }
}

@theme {
  --breakpoint-*: initial;
${Object.entries(breakpointWidthsPx)
  .map(([name, value]) => `  --breakpoint-${name}: ${pxToRem(value)};`)
  .join('\n')}
  --font-sans: ${readBootstrapVariable('light', 'font-sans-serif')};
  --font-mono: ${readBootstrapVariable('light', 'font-monospace')};
  --radius-md: ${pxToRem(MD_RADIUS_PX)};
}

@theme inline {
${names.map((name) => `  --color-${name}: var(--${name});`).join('\n')}
}
`
}

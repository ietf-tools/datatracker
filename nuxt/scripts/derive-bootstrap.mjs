// Writes design/bootstrap.json from the --bs-* custom properties in Datatracker's compiled
// Bootstrap CSS. The output is committed, so the Nuxt build does not depend on Django build
// output. It MUST be re-run when the Bootstrap theme changes:
//   node scripts/derive-bootstrap.mjs [path/to/ietf.css]
//   node scripts/derive-bootstrap.mjs [path/to/ietf.css]
import { readFileSync, writeFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const source = resolve(here, process.argv[2] ?? '../../ietf/static/dist/ietf/css/ietf.css')
const css = readFileSync(source, 'utf8')

/** One `--bs-name: value` declaration in a rule body. */
const BOOTSTRAP_VARIABLE_PATTERN = /(--bs-[\w-]+):([^;]+)/g
/** The Sass map of grid breakpoints. */
const GRID_BREAKPOINTS_MAP_PATTERN = /\$grid-breakpoints:\s*\(([^)]*)\)/
/** One `name: 576px` entry of the breakpoints map. */
const GRID_BREAKPOINT_PATTERN = /(\w+):\s*(\d+)(px)?/g

/** The rules of the CSS whose selector list matches `selectorPattern`, with the body in the first group. */
const buildRuleBodyPattern = (selectorPattern) => new RegExp(`${selectorPattern}\\{([^}]*)\\}`, 'g')

const collectBootstrapVariables = (selectorPattern) => {
  const vars = {}
  for (const [, body] of css.matchAll(buildRuleBodyPattern(selectorPattern))) {
    for (const [, name, value] of body.matchAll(BOOTSTRAP_VARIABLE_PATTERN)) {
      vars[name] = value.trim()
    }
  }
  return vars
}

const light = collectBootstrapVariables(String.raw`:root,\[data-bs-theme=light\]`)
const dark = collectBootstrapVariables(String.raw`\[data-bs-theme=dark\]`)
// Breakpoints are Sass constants, not CSS variables, so read them from Bootstrap's own source.
const scss = readFileSync(resolve(here, '../../node_modules/bootstrap/scss/_variables.scss'), 'utf8')
const gridBlock = scss.match(GRID_BREAKPOINTS_MAP_PATTERN)?.[1] ?? ''
const breakpointWidthsPx = Object.fromEntries(
  [...gridBlock.matchAll(GRID_BREAKPOINT_PATTERN)].map(([, name, value]) => [name, Number(value)])
)

if (!Object.keys(light).length || !Object.keys(dark).length) {
  throw new Error(`No --bs-* variables found in ${source}`)
}

writeFileSync(
  resolve(here, '../design/bootstrap.json'),
  JSON.stringify({ breakpointWidthsPx, light, dark }, null, 2) + '\n'
)
console.log(`Wrote design/bootstrap.json (${Object.keys(light).length} light, ${Object.keys(dark).length} dark variables)`)

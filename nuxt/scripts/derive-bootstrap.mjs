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

const collect = (selectorPattern) => {
  const vars = {}
  for (const [, body] of css.matchAll(new RegExp(`${selectorPattern}\\{([^}]*)\\}`, 'g'))) {
    for (const [, name, value] of body.matchAll(/(--bs-[\w-]+):([^;]+)/g)) {
      vars[name] = value.trim()
    }
  }
  return vars
}

const light = collect(String.raw`:root,\[data-bs-theme=light\]`)
const dark = collect(String.raw`\[data-bs-theme=dark\]`)
// Breakpoints are Sass constants, not CSS variables, so read them from Bootstrap's own source.
const scss = readFileSync(resolve(here, '../../node_modules/bootstrap/scss/_variables.scss'), 'utf8')
const gridBlock = scss.match(/\$grid-breakpoints:\s*\(([^)]*)\)/)?.[1] ?? ''
const breakpoints = Object.fromEntries(
  [...gridBlock.matchAll(/(\w+):\s*(\d+)(px)?/g)].map(([, name, value]) => [name, Number(value)])
)

if (!Object.keys(light).length || !Object.keys(dark).length) {
  throw new Error(`No --bs-* variables found in ${source}`)
}

writeFileSync(
  resolve(here, '../design/bootstrap.json'),
  JSON.stringify({ breakpoints, light, dark }, null, 2) + '\n'
)
console.log(`Wrote design/bootstrap.json (${Object.keys(light).length} light, ${Object.keys(dark).length} dark variables)`)

// Writes app/assets/css/tokens.css from design/tokens.ts:  node scripts/build-tokens.ts
import { writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { renderTokensCss } from '../design/tokens.ts'

const out = fileURLToPath(new URL('../app/assets/css/tokens.css', import.meta.url))
writeFileSync(out, renderTokensCss())
console.log('Wrote app/assets/css/tokens.css')

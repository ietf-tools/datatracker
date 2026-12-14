import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { parse as parseSfc } from '@vue/compiler-sfc'
import { parse as parseTemplate, NodeTypes, type RootNode, type TemplateChildNode } from '@vue/compiler-dom'
import { describe, expect, test } from 'vitest'

// oxlint checks the script of a .vue file but not its template, so the ban on type assertions
// ("Do not assert types" in CODING_STANDARDS.md) is checked here, on the expressions of every template.
const FORBIDDEN_NODE_TYPES = new Set(['TSAsExpression', 'TSTypeAssertion', 'TSNonNullExpression', 'TSSatisfiesExpression'])
const ALLOWED_AS_CONST = 'const'

const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null

/** Finds the forbidden syntax in a Babel AST. `as const` is allowed. */
const findForbiddenSyntax = (node: unknown, found: string[] = []): string[] => {
  if (Array.isArray(node)) {
    for (const child of node) findForbiddenSyntax(child, found)
  } else if (isRecord(node)) {
    const typeAnnotation = node.typeAnnotation
    const isAsConst = isRecord(typeAnnotation) && isRecord(typeAnnotation.typeName) && typeAnnotation.typeName.name === ALLOWED_AS_CONST
    if (typeof node.type === 'string' && FORBIDDEN_NODE_TYPES.has(node.type) && !isAsConst) {
      found.push(node.type)
    }
    for (const [key, child] of Object.entries(node)) {
      if (key === 'loc' || key === 'extra') {
        continue
      }
      findForbiddenSyntax(child, found)
    }
  }
  return found
}

const findInTemplate = (node: RootNode | TemplateChildNode, found: string[]) => {
  if (node.type === NodeTypes.INTERPOLATION && node.content.type === NodeTypes.SIMPLE_EXPRESSION) {
    findForbiddenSyntax(node.content.ast, found)
  }
  if (node.type === NodeTypes.ELEMENT) {
    for (const prop of node.props) {
      if (prop.type !== NodeTypes.DIRECTIVE) {
        continue
      }
      for (const exp of [prop.exp, prop.arg]) {
        if (exp?.type !== NodeTypes.SIMPLE_EXPRESSION) {
          continue
        }
        findForbiddenSyntax(exp.ast, found)
      }
    }
  }
  // The parser only makes element, text, comment and interpolation nodes. v-if and v-for are turned into their own nodes later.
  if (node.type !== NodeTypes.ELEMENT && node.type !== NodeTypes.ROOT) {
    return
  }
  for (const child of node.children) {
    findInTemplate(child, found)
  }
}

const listVueFiles = (directory: string): string[] =>
  readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name)
    if (entry.isDirectory()) return entry.name === 'generated' ? [] : listVueFiles(path)
    return entry.name.endsWith('.vue') ? [path] : []
  })

describe('Vue templates', () => {
  test('do not assert types', () => {
    const offenders: string[] = []
    for (const path of listVueFiles('app')) {
      const { descriptor } = parseSfc(readFileSync(path, 'utf8'), { filename: path })
      const template = descriptor.template
      if (!template) continue
      const root = parseTemplate(template.content, { prefixIdentifiers: true, expressionPlugins: ['typescript'] })
      const found: string[] = []
      findInTemplate(root, found)
      if (!found.length) continue
      offenders.push(`${path}: ${found.join(', ')}`)
    }
    expect(offenders).toEqual([])
  })
})

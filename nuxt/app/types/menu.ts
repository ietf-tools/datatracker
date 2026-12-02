import type { z } from 'zod'
import type { zMenuNode } from '~/api/generated/zod.gen'

/**
 * A node in a navigation menu, inferred from the generated Zod schema (the OpenAPI contract).
 * The generator cannot express recursion, so `children` is restated here.
 * Terms follow WCAG/ARIA: `label` is the text, `href` the link target. A node with `children` and
 * no `href` is a labelled group. `id` marks a node that per-user items can be appended to.
 */
export type MenuNode = Omit<z.infer<typeof zMenuNode>, 'children'> & { children?: MenuNode[] }

import type { z } from 'zod'
import type { zMenuNode } from '~/api/generated/zod.gen'

/**
 * Menu tree node, inferred from the generated Zod schema. The generator cannot express recursion,
 * so `children` is restated. `label` is the text and `href` the link target. A node with
 * `children` and no `href` is a labelled group. Per-user items are appended to the node whose
 * `id` matches.
 */
export type MenuNode = Omit<z.infer<typeof zMenuNode>, 'children'> & { children?: MenuNode[] }

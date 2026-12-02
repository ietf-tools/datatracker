/**
 * A node in a navigation menu. Recursive, but only rendered to a limited depth.
 * Terms follow WCAG/ARIA: `label` is the text, `href` the link target.
 * A node with `children` and no `href` is a labelled group; with both it is a link that also
 * has related items. `id` marks a node that per-user items can be appended to.
 */
export type MenuNode = {
  label: string
  href?: string
  children?: MenuNode[]
  id?: string
}

import type { MenuNode } from '~/types/menu'

/**
 * Returns a copy of `menu` with each list in `items` appended to the `children` of the node
 * whose `id` matches the key. Keys that match no node are ignored.
 */
export const mergeMenuItems = (menu: MenuNode[], items: Record<string, MenuNode[]>): MenuNode[] =>
  menu.map((node) => {
    const extra = node.id ? items[node.id] : undefined
    const children = node.children ? mergeMenuItems(node.children, items) : undefined
    if (!extra?.length) {
      return children ? { ...node, children } : { ...node }
    }
    return { ...node, children: [...(children ?? []), ...extra] }
  })

/** True for a node that is a labelled group rather than a link. */
export const isGroup = (node: MenuNode): boolean => !node.href && Boolean(node.children?.length)

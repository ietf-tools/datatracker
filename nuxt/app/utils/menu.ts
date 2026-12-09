import type { MenuGroup, MenuLink, MenuNode } from '~/types/menu'

/**
 * Returns a copy of `menu` with each list in `items` appended to the `children` of the node
 * whose `id` matches the key. Keys that match no node are ignored.
 */
export const mergeMenuItems = (menu: MenuNode[], items: Record<string, MenuNode[]>): MenuNode[] =>
  menu.map((node) => {
    const merged: MenuNode = { ...node }
    if (node.children) {
      merged.children = mergeMenuItems(node.children, items)
    }
    const extra = node.id ? items[node.id] : undefined
    if (extra?.length) {
      merged.children = [...(merged.children ?? []), ...extra]
    }
    return merged
  })

/** True for a node that links somewhere. */
export const isLink = (node: MenuNode): node is MenuLink => Boolean(node.href)

/** True for a node that is a labelled group rather than a link. A node with neither is neither. */
export const isGroup = (node: MenuNode): node is MenuGroup => !isLink(node) && Boolean(node.children?.length)

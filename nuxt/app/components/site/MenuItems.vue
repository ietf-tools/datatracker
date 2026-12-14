<template>
  <ul class="m-0 list-none p-0">
    <li v-for="(node, index) in nodes" :key="`${index}-${node.label}`">
      <template v-if="isLink(node)">
        <Anchor
          :href="node.href"
          :data-node-id="node.id"
          class="block rounded-sm px-4 py-1 text-fg-default no-underline hover:bg-bg-body-alt hover:underline"
          @focus="props.activateMenuNode?.(node)"
          @mouseenter="props.activateMenuNode?.(node)"
          @keydown="props.interceptLinkKeydown?.($event)">
          {{ node.label }}
        </Anchor>
      </template>
      <template v-else-if="isGroup(node)">
        <p :id="`${labelId}-${index}`" class="m-0 px-4 pt-2 pb-1 text-sm font-semibold text-fg-muted">{{ node.label }}</p>
        <MenuItems
          :nodes="node.children"
          :depth="depth + 1"
          :activate-menu-node="activateMenuNode"
          :intercept-link-keydown="interceptLinkKeydown"
          :aria-labelledby="`${labelId}-${index}`" />
      </template>
    </li>
  </ul>
</template>

<script setup lang="ts">
import type { MenuNode } from '~/types/menu'
import { isGroup, isLink } from '~/utils/menu'

// Renders links and labelled groups recursively. `activateMenuNode` and `interceptLinkKeydown` let GroupsPanel
// observe link focus and hover.
type Props = {
  nodes: MenuNode[]
  depth?: number
  activateMenuNode?: (node: MenuNode) => void
  interceptLinkKeydown?: (event: KeyboardEvent) => void
}
const props = withDefaults(
  defineProps<Props>(),
  { depth: 0 }
)
const labelId = useId()
</script>

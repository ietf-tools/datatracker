<script setup lang="ts">
import type { MenuNode } from '~/types/menu'

// Renders a list of menu nodes: links, and labelled groups (a label plus a nested list).
// Recursive, but real menus are only one or two levels deep. `activate` and `onLinkKeydown` let a
// parent panel (GroupsPanel) react to a link being focused or hovered.
const props = withDefaults(
  defineProps<{
    nodes: MenuNode[]
    depth?: number
    activate?: (node: MenuNode) => void
    onLinkKeydown?: (event: KeyboardEvent) => void
  }>(),
  { depth: 0 }
)
const labelId = useId()
</script>

<template>
  <ul class="m-0 list-none p-0">
    <li v-for="(node, index) in nodes" :key="`${index}-${node.label}`">
      <template v-if="node.href">
        <AppLink
          :href="node.href"
          :data-node-id="node.id"
          class="block rounded-sm px-4 py-1 text-fg no-underline hover:bg-surface-alt hover:underline"
          @focus="props.activate?.(node)"
          @mouseenter="props.activate?.(node)"
          @keydown="props.onLinkKeydown?.($event)">
          {{ node.label }}
        </AppLink>
      </template>
      <template v-else-if="node.children?.length">
        <p :id="`${labelId}-${index}`" class="m-0 px-4 pt-2 pb-1 text-sm text-menu-label">{{ node.label }}</p>
        <MenuItems
          :nodes="node.children"
          :depth="depth + 1"
          :activate="activate"
          :on-link-keydown="onLinkKeydown"
          :aria-labelledby="`${labelId}-${index}`" />
      </template>
    </li>
  </ul>
</template>

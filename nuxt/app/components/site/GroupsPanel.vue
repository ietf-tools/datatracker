<script setup lang="ts">
import type { MenuNode } from '~/types/menu'

// The Groups menu: parents on the left; the groups under the active parent on the right.
// The parent links go to server-rendered pages, so selecting a parent only previews its groups:
// arrow right moves into the groups, arrow left returns.
const props = defineProps<{ nodes: MenuNode[] }>()

const { data: groupMenu, load } = useGroupMenu()
const active = ref<string | null>(null)
const listRef = ref<HTMLElement | null>(null)
const paneRef = ref<HTMLElement | null>(null)

onMounted(async () => {
  try {
    await load()
  } catch (error) {
    console.error('Could not load the group lists', error)
  }
})

const activeGroups = computed(() => (active.value && groupMenu.value ? groupMenu.value[active.value] : undefined))
const activeLabel = computed(() => props.nodes.find((node) => node.id === active.value)?.label)

const onParentKeydown = (event: KeyboardEvent) => {
  if (event.key === 'ArrowRight') {
    const first = paneRef.value?.querySelector<HTMLElement>('a')
    if (first) {
      event.preventDefault()
      first.focus()
    }
  }
}

const onPaneKeydown = (event: KeyboardEvent) => {
  if (event.key === 'ArrowLeft') {
    event.preventDefault()
    listRef.value?.querySelector<HTMLElement>(`[data-node-id="${active.value}"]`)?.focus()
  }
}
</script>

<template>
  <div class="flex gap-2">
    <ul ref="listRef" class="m-0 min-w-52 list-none p-0">
      <li v-for="(node, index) in nodes" :key="`${index}-${node.label}`">
        <template v-if="node.href">
          <AppLink
            :href="node.href"
            :data-node-id="node.id"
            class="block rounded-sm px-4 py-1 text-fg no-underline hover:bg-surface-alt hover:underline"
            :aria-current="active && node.id === active ? 'true' : undefined"
            @focus="active = node.id ?? null"
            @mouseenter="active = node.id ?? null"
            @keydown="onParentKeydown">
            {{ node.label }}
          </AppLink>
        </template>
        <template v-else-if="node.children?.length">
          <MenuItems :nodes="[node]" />
        </template>
      </li>
    </ul>
    <div v-if="activeGroups" ref="paneRef" class="max-h-96 min-w-64 overflow-y-auto border-l border-edge" @keydown="onPaneKeydown">
      <p class="m-0 px-4 pt-1 pb-1 text-sm text-menu-label">{{ activeLabel }}</p>
      <MenuItems :nodes="activeGroups" />
    </div>
  </div>
</template>

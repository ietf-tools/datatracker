<template>
  <!-- The parent list sets the height, up to the space below the header. The pane fills it and
       scrolls. -->
  <div class="flex max-h-(--panel-max-height)">
    <div ref="listRef" class="min-w-52 shrink-0 overflow-y-auto">
      <MenuItems :nodes="props.nodes" :activate="activate" :on-link-keydown="onParentKeydown" />
    </div>
    <div v-if="activeGroups" class="relative w-72 border-l border-edge">
      <div ref="paneRef" data-testid="group-pane" class="absolute inset-0 overflow-y-auto" @keydown="onPaneKeydown">
        <p class="m-0 px-4 pt-1 pb-1 text-sm text-menu-label">{{ active?.label }}</p>
        <MenuItems :nodes="activeGroups" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { MenuNode } from '~/types/menu'

// Groups menu. Parent links are on the left and the groups of the active parent on the right.
// Parent links go to server-rendered pages, so focus and hover only preview the groups.
// ArrowRight moves into the pane and ArrowLeft returns.
const props = defineProps<{ nodes: MenuNode[] }>()

const { data: groupMenu, load } = useGroupMenu()
const active = ref<MenuNode | null>(null)
const listRef = ref<HTMLElement | null>(null)
const paneRef = ref<HTMLElement | null>(null)

onMounted(async () => {
  try {
    await load()
  } catch (error) {
    console.error('Could not load the group lists', error)
  }
})

const activeGroups = computed(() => {
  const id = active.value?.id
  if (!id || !groupMenu.value) {
    return undefined
  }
  return groupMenu.value[id]
})

const activate = (node: MenuNode) => {
  active.value = node
}

const onParentKeydown = (event: KeyboardEvent) => {
  if (event.key === 'ArrowRight') {
    const first = paneRef.value?.querySelector<HTMLElement>('a')
    if (first) {
      event.preventDefault()
      event.stopPropagation() // NavigationMenu would otherwise move focus again
      first.focus()
    }
  }
}

const onPaneKeydown = (event: KeyboardEvent) => {
  if (event.key === 'ArrowLeft' && active.value?.id) {
    event.preventDefault()
    event.stopPropagation()
    listRef.value?.querySelector<HTMLElement>(`[data-node-id="${active.value.id}"]`)?.focus()
  }
}
</script>

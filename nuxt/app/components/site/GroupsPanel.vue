<script setup lang="ts">
import type { MenuNode } from '~/types/menu'

// The Groups menu: the area/parent links on the left; the groups under the active parent on the
// right. The parent links go to server-rendered pages, so focusing or hovering a parent only
// previews its groups: arrow right moves into them, arrow left returns.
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

const activeGroups = computed(() => (active.value?.id && groupMenu.value ? groupMenu.value[active.value.id] : undefined))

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

<template>
  <div class="flex gap-2">
    <div ref="listRef" class="min-w-52">
      <MenuItems :nodes="props.nodes" :activate="activate" :on-link-keydown="onParentKeydown" />
    </div>
    <div
      v-if="activeGroups"
      ref="paneRef"
      class="max-h-96 min-w-64 overflow-y-auto border-l border-edge"
      @keydown="onPaneKeydown">
      <p class="m-0 px-4 pt-1 pb-1 text-sm text-menu-label">{{ active?.label }}</p>
      <MenuItems :nodes="activeGroups" />
    </div>
  </div>
</template>

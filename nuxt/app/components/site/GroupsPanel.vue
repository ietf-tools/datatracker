<template>
  <!-- The parent list sets the height, up to the space below the header. The pane fills it and
       scrolls. -->
  <div class="flex max-h-(--panel-max-height)">
    <div ref="listRef" class="min-w-52 shrink-0 overflow-y-auto">
      <MenuItems :nodes="props.nodes" :activate-menu-node="activateGroupNode" :intercept-link-keydown="focusGroupPaneOnArrowRight" />
    </div>
    <div v-if="activeGroups" class="relative w-72 border-l border-edge-default">
      <div ref="paneRef" data-testid="group-pane" class="absolute inset-0 overflow-y-auto" @keydown="focusParentLinkOnArrowLeft">
        <p class="m-0 px-4 pt-1 pb-1 text-sm font-semibold text-fg-muted">{{ active?.label }}</p>
        <MenuItems :nodes="activeGroups" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { invariant } from 'es-toolkit'
import { groupMenuResponseSchema } from '~/api/generated/zod.gen'
import type { MenuNode } from '~/types/menu'
import { API_GROUP_MENU_PATH } from '~/utils/urls'

// Groups menu. Parent links are on the left and the groups of the active parent on the right.
// Parent links go to server-rendered pages, so focus and hover only preview the groups.
// ArrowRight moves into the pane and ArrowLeft returns.
type Props = { nodes: MenuNode[] }
const props = defineProps<Props>()

// The group lists are fetched in the browser when the first panel mounts.
const { $fetchAnon } = useNuxtApp()
const { data: groupMenu, error: groupMenuError } = useAsyncData('components/site/GroupsPanel', () => $fetchAnon(API_GROUP_MENU_PATH, { schema: groupMenuResponseSchema }), {
  server: false
})
logFailure(groupMenuError, 'Could not load the group lists')
const active = ref<MenuNode | null>(null)
const listRef = ref<HTMLElement | null>(null)
const paneRef = ref<HTMLElement | null>(null)


const activeGroups = computed(() => {
  const id = active.value?.id
  if (!id || !groupMenu.value) {
    return undefined
  }
  return groupMenu.value[id]
})

const activateGroupNode = (node: MenuNode) => {
  active.value = node
}

const focusGroupPaneOnArrowRight = (event: KeyboardEvent) => {
  if (event.key !== 'ArrowRight') {
    return
  }
  const first = paneRef.value?.querySelector('a')
  if (!first) {
    return
  }
  event.preventDefault()
  event.stopPropagation() // NavigationMenu would otherwise move focus again
  first.focus()
}

const focusParentLinkOnArrowLeft = (event: KeyboardEvent) => {
  if (event.key !== 'ArrowLeft') {
    return
  }
  const activeId = active.value?.id
  invariant(activeId, 'The group pane is open without an active parent link')
  event.preventDefault()
  event.stopPropagation()
  const parentLink = listRef.value?.querySelector(`[data-node-id="${activeId}"]`)
  invariant(parentLink instanceof HTMLElement, `The parent link ${activeId} is not in the list`)
  parentLink.focus()
}
</script>

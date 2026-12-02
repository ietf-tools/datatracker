<script setup lang="ts">
import { NavigationMenuContent, NavigationMenuItem, NavigationMenuList, NavigationMenuRoot, NavigationMenuTrigger } from 'reka-ui'
import type { MenuNode } from '~/types/menu'

// Desktop main navigation: the disclosure pattern for site navigation (a button toggles a panel of
// links), not an ARIA menu. Hidden below the lg breakpoint, where MobileNav takes over.
defineProps<{ menu: MenuNode[] }>()

const current = ref('')
const route = useRoute()
watch(() => route.fullPath, () => (current.value = ''))
const mounted = ref(false)
onMounted(() => (mounted.value = true))
</script>

<template>
  <NavigationMenuRoot v-model="current" aria-label="Main" :disable-hover-trigger="true" class="hidden lg:block">
    <NavigationMenuList class="m-0 flex list-none items-center p-0">
      <NavigationMenuItem v-for="node in menu" :key="node.label" :value="node.label" class="relative">
        <NavigationMenuTrigger
          :disabled="!mounted"
          class="group flex items-center gap-1 rounded-md p-2 text-nav-fg hover:text-fg">
          {{ node.label }}
          <svg class="size-3 transition-transform group-data-[state=open]:rotate-180" viewBox="0 0 12 12" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4l4 4 4-4" /></svg>
        </NavigationMenuTrigger>
        <NavigationMenuContent class="absolute top-full left-0 z-20 mt-1 rounded-md border border-menu-edge bg-menu py-2 shadow-lg">
          <GroupsPanel v-if="node.id === 'groups'" :nodes="node.children ?? []" />
          <div v-else class="min-w-56"><MenuItems :nodes="node.children ?? []" /></div>
        </NavigationMenuContent>
      </NavigationMenuItem>
    </NavigationMenuList>
  </NavigationMenuRoot>
</template>

<template>
  <NavigationMenuRoot v-model="current" aria-label="Main" :disable-hover-trigger="true" class="hidden grow items-center lg:flex">
    <NavigationMenuList class="m-0 flex list-none flex-row flex-nowrap p-0">
      <NavigationMenuItem v-for="node in menu" :key="node.label" :value="node.label" class="relative">
        <NavigationMenuTrigger :disabled="!mounted" class="block px-2 py-2 whitespace-nowrap text-nav-fg hover:text-fg">
          {{ node.label }}{{ ' ' }}<CaretIcon />
        </NavigationMenuTrigger>
        <NavigationMenuContent class="absolute top-full left-0 z-20 mt-1 w-max rounded-md border border-menu-edge bg-menu py-2 shadow-lg">
          <GroupsPanel v-if="node.id === 'groups'" :nodes="node.children ?? []" />
          <div v-else class="max-h-(--panel-max-height) min-w-56 overflow-y-auto"><MenuItems :nodes="node.children ?? []" /></div>
        </NavigationMenuContent>
      </NavigationMenuItem>
      <NavigationMenuItem :data-pending="pending ? '' : undefined" :class="pending ? 'invisible' : ''" :inert="pending || undefined">
        <UserMenu :node="user" :label="label" :sign-out="signOut" />
      </NavigationMenuItem>
    </NavigationMenuList>
  </NavigationMenuRoot>
</template>

<script setup lang="ts">
import { NavigationMenuContent, NavigationMenuItem, NavigationMenuList, NavigationMenuRoot, NavigationMenuTrigger } from 'reka-ui'
import type { MenuNode } from '~/types/menu'

// Disclosure pattern (a button toggles a panel of links), not an ARIA menu. Hidden below lg,
// where MobileNav takes over. The User menu is the last item, as in the Django navbar.
defineProps<{
  menu: MenuNode[]
  user: MenuNode
  label: string
  signOut?: { action: string; csrf_token: string } | null
  pending: boolean
}>()

const current = ref('')
const route = useRoute()
watch(() => route.fullPath, () => (current.value = ''))
const mounted = ref(false)
onMounted(() => (mounted.value = true))
</script>

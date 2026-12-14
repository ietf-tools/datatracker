<template>
  <NavigationMenuRoot v-model="openMenuLabel" aria-label="Main" :disable-hover-trigger="true" class="hidden grow items-center lg:flex">
    <NavigationMenuList class="m-0 flex list-none flex-row flex-nowrap p-0">
      <NavigationMenuItem v-for="node in menu" :key="node.label" :value="node.label" class="relative">
        <NavigationMenuTrigger :disabled="!isMounted" class="block px-2 py-2 whitespace-nowrap text-fg-nav hover:text-fg-default">
          {{ node.label }}{{ ' ' }}<CaretIcon />
        </NavigationMenuTrigger>
        <NavigationMenuContent class="absolute top-full left-0 z-20 mt-1 w-max rounded-md border border-edge-menu bg-bg-menu py-2 shadow-lg">
          <GroupsPanel v-if="node.id === 'groups'" :nodes="node.children ?? []" />
          <div v-else class="max-h-(--panel-max-height) min-w-56 overflow-y-auto"><MenuItems :nodes="node.children ?? []" /></div>
        </NavigationMenuContent>
      </NavigationMenuItem>
      <NavigationMenuItem :data-pending="isPending ? '' : undefined" :class="isPending ? 'invisible' : ''" :inert="isPending || undefined">
        <UserMenu :node="user" :label="label" :sign-out-form="signOutForm" />
      </NavigationMenuItem>
    </NavigationMenuList>
  </NavigationMenuRoot>
</template>

<script setup lang="ts">
import { useMounted } from '@vueuse/core'
import { NavigationMenuContent, NavigationMenuItem, NavigationMenuList, NavigationMenuRoot, NavigationMenuTrigger } from 'reka-ui'
import type { SignOut } from '~/types/api'
import type { MenuNode } from '~/types/menu'

// Disclosure pattern (a button toggles a panel of links), not an ARIA menu. Hidden below lg,
// where MobileNav takes over. The User menu is the last item, as in the Django navbar.
type Props = {
  menu: MenuNode[]
  user: MenuNode
  label: string
  signOutForm?: SignOut | null
  isPending: boolean
}
defineProps<Props>()

const openMenuLabel = ref('')
const route = useRoute()
watch(() => route.fullPath, () => (openMenuLabel.value = ''))
const isMounted = useMounted()
</script>

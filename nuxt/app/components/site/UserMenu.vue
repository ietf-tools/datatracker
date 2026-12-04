<template>
  <!-- Not modal. Modal mode sets aria-hidden on the focusable rest of the page, which axe reports. -->
  <DropdownMenuRoot :modal="false">
    <!-- NavigationMenuLink registers the trigger with the main nav, so Left/Right arrows reach it. -->
    <NavigationMenuLink as-child>
      <DropdownMenuTrigger class="block px-2 py-2 whitespace-nowrap text-nav-fg hover:text-fg">
        {{ label }}{{ ' ' }}<CaretIcon />
      </DropdownMenuTrigger>
    </NavigationMenuLink>
    <DropdownMenuPortal>
      <DropdownMenuContent align="end" :side-offset="4" :class="contentClass">
        <DropdownMenuGroup v-if="signOut">
          <form ref="formRef" method="post" :action="signOut.action">
            <input type="hidden" name="csrfmiddlewaretoken" :value="signOut.csrf_token" />
            <DropdownMenuItem :class="`${itemClass} w-full`" @select="formRef?.submit()">Sign out</DropdownMenuItem>
          </form>
        </DropdownMenuGroup>
        <template v-for="child in node.children" :key="child.label">
          <DropdownMenuItem v-if="child.href" as-child>
            <a :href="child.href" :class="itemClass">{{ child.label }}</a>
          </DropdownMenuItem>
          <DropdownMenuSub v-else-if="child.children?.length">
            <DropdownMenuSubTrigger :class="`${itemClass} flex items-center justify-between`">
              {{ child.label }}
              <svg class="size-3" viewBox="0 0 12 12" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 2l4 4-4 4" /></svg>
            </DropdownMenuSubTrigger>
            <DropdownMenuPortal>
              <DropdownMenuSubContent :class="contentClass">
                <DropdownMenuItem v-for="leaf in child.children" :key="leaf.label" as-child>
                  <a :href="leaf.href" :class="itemClass">{{ leaf.label }}</a>
                </DropdownMenuItem>
              </DropdownMenuSubContent>
            </DropdownMenuPortal>
          </DropdownMenuSub>
        </template>
      </DropdownMenuContent>
    </DropdownMenuPortal>
  </DropdownMenuRoot>
</template>

<script setup lang="ts">
import {
  DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel, DropdownMenuPortal,
  DropdownMenuRoot, DropdownMenuSub, DropdownMenuSubContent, DropdownMenuSubTrigger, DropdownMenuTrigger, NavigationMenuLink
} from 'reka-ui'
import type { MenuNode } from '~/types/menu'

// ARIA menu button for account actions, including Sign out.
const props = defineProps<{
  node: MenuNode
  label: string
  signOut?: { action: string; csrf_token: string } | null
}>()
const formRef = ref<HTMLFormElement | null>(null)
const itemClass = 'block rounded-sm px-4 py-1 text-fg no-underline data-[highlighted]:bg-surface-alt'
const contentClass = 'z-30 max-h-(--reka-dropdown-menu-content-available-height) min-w-56 overflow-y-auto rounded-md border border-menu-edge bg-menu py-2 shadow-lg'
</script>

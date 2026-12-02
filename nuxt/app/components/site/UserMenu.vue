<script setup lang="ts">
import {
  DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel, DropdownMenuPortal,
  DropdownMenuRoot, DropdownMenuSub, DropdownMenuSubContent, DropdownMenuSubTrigger, DropdownMenuTrigger
} from 'reka-ui'
import type { MenuNode } from '~/types/menu'

// ARIA menu button for account actions, including Sign out.
const props = defineProps<{
  node: MenuNode
  label: string
  signOut?: { action: string; csrf_token: string } | null
}>()
const formRef = ref<HTMLFormElement | null>(null)
const itemClass = 'block cursor-default rounded-sm px-4 py-1 text-fg no-underline outline-none data-[highlighted]:bg-surface-alt'
const contentClass = 'z-30 min-w-56 rounded-md border border-menu-edge bg-menu py-2 shadow-lg'
</script>

<template>
  <!-- Not modal. Modal mode sets aria-hidden on the focusable rest of the page, which axe reports. -->
  <DropdownMenuRoot :modal="false">
    <DropdownMenuTrigger class="group flex items-center gap-1 rounded-md p-2 text-nav-fg hover:text-fg">
      {{ label }}
      <svg class="size-3 transition-transform group-data-[state=open]:rotate-180" viewBox="0 0 12 12" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4l4 4 4-4" /></svg>
    </DropdownMenuTrigger>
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

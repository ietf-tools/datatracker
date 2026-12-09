<template>
  <DialogRoot v-model:open="isOpen">
    <!-- Same box as Bootstrap's navbar toggler. -->
    <DialogTrigger aria-label="Menu" class="rounded-md border border-edge-default px-3 py-1 text-xl leading-none text-fg-nav lg:hidden">
      <svg class="size-7.5" viewBox="0 0 30 30" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-miterlimit="10"><path d="M4 7h22M4 15h22M4 23h22" /></svg>
    </DialogTrigger>
    <DialogPortal>
      <DialogOverlay class="fixed inset-0 z-40 bg-black/50" />
      <DialogContent
        :aria-describedby="undefined"
        class="fixed inset-y-0 right-0 z-50 w-full max-w-sm overflow-y-auto bg-bg-body p-3 text-fg-default shadow-lg">
        <div class="mb-2 flex items-center justify-between">
          <DialogTitle class="m-0 text-xl">Menu</DialogTitle>
          <DialogClose class="rounded-md border border-edge-strong px-3 py-1.5">Close</DialogClose>
        </div>
        <nav aria-label="Main">
          <AccordionRoot type="single" :collapsible="true" as="ul" class="m-0 list-none p-0">
            <AccordionItem v-for="node in nodes" :key="node.label" :value="node.label" as="li" class="border-t border-edge-default">
              <AccordionHeader class="m-0 text-base font-normal">
                <AccordionTrigger class="group flex w-full items-center justify-between p-3 text-left">
                  {{ node.label }}
                  <svg class="size-3 transition-transform group-data-[state=open]:rotate-180" viewBox="0 0 12 12" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4l4 4 4-4" /></svg>
                </AccordionTrigger>
              </AccordionHeader>
              <AccordionContent>
                <MenuItems :nodes="node.children ?? []" />
                <form v-if="node === user && signOutForm" method="post" :action="signOutForm.post_url">
                  <input type="hidden" name="csrfmiddlewaretoken" :value="signOutForm.csrf_token" />
                  <button type="submit" class="block w-full rounded-sm px-4 py-1 text-left hover:bg-bg-body-alt">Sign out</button>
                </form>
              </AccordionContent>
            </AccordionItem>
          </AccordionRoot>
        </nav>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>

<script setup lang="ts">
import {
  AccordionContent, AccordionHeader, AccordionItem, AccordionRoot, AccordionTrigger,
  DialogClose, DialogContent, DialogOverlay, DialogPortal, DialogRoot, DialogTitle, DialogTrigger
} from 'reka-ui'
import type { SignOut } from '~/types/api'
import type { MenuNode } from '~/types/menu'

// Below lg, a dialog containing an accordion of the menu tree, including the User menu. Links only.
type Props = {
  menu: MenuNode[]
  user: MenuNode
  signOutForm?: SignOut | null
}
const props = defineProps<Props>()
const isOpen = ref(false)
const route = useRoute()
watch(() => route.fullPath, () => (isOpen.value = false))
const nodes = computed(() => [...props.menu, props.user])
</script>

<script setup lang="ts">
import { ToastAction, ToastClose, ToastDescription, ToastProvider, ToastRoot, ToastTitle, ToastViewport } from 'reka-ui'

// Site-wide status notice (an incident or maintenance message). Same endpoint and dismissal
// storage as Datatracker, so a notice dismissed on a Django page stays dismissed here. It never
// times out on its own (WCAG 2.2.1): the reader dismisses it.
type Status = { hasMessage: boolean; id?: number; title?: string; body?: string; url?: string; date?: string }

const STORAGE_KEY = 'status-dismissed'
const status = ref<Status | null>(null)
const open = ref(false)

const dismissedIds = (): number[] => {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]')
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

const onOpenChange = (value: boolean) => {
  open.value = value
  if (!value && status.value?.id !== undefined) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify([status.value.id, ...dismissedIds()]))
    } catch {
      // Storage may be unavailable; the notice simply shows again next time.
    }
  }
}

onMounted(async () => {
  try {
    const latest = await $fetch<Status>('/status/latest.json')
    if (latest.hasMessage && latest.id !== undefined && !dismissedIds().includes(latest.id)) {
      status.value = latest
      open.value = true
    }
  } catch (error) {
    console.error('Could not load the site status', error)
  }
})
</script>

<template>
  <ToastProvider :duration="Infinity" label="Site status">
    <ToastRoot
      v-if="status"
      :open="open"
      :data-testid="`status-${status.id}`"
      class="rounded-md border border-menu-edge bg-menu p-4 text-fg shadow-lg"
      @update:open="onOpenChange">
      <ToastTitle class="m-0 font-semibold">{{ status.title }}</ToastTitle>
      <ToastDescription class="m-0 mt-1">{{ status.body }}</ToastDescription>
      <p class="m-0 mt-1 text-sm text-fg-muted">{{ status.date }}</p>
      <div class="mt-2 flex items-center gap-4">
        <ToastAction as-child alt-text="Read more about this notice">
          <a :href="status.url">Read more<span class="sr-only"> about {{ status.title }}</span></a>
        </ToastAction>
        <ToastClose class="rounded-md border border-edge-strong px-3 py-1">Dismiss</ToastClose>
      </div>
    </ToastRoot>
    <ToastViewport class="fixed right-3 bottom-3 z-50 m-0 flex w-96 max-w-[calc(100vw-1.5rem)] list-none flex-col gap-2 p-0 outline-none" />
  </ToastProvider>
</template>

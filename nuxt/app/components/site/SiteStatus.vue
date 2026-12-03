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
    <ToastViewport class="fixed right-3 bottom-3 left-3 z-50 m-0 flex list-none sm:left-auto sm:w-96 flex-col gap-2 p-0" />
  </ToastProvider>
</template>

<script setup lang="ts">
import { ToastAction, ToastClose, ToastDescription, ToastProvider, ToastRoot, ToastTitle, ToastViewport } from 'reka-ui'
import { STATUS_LATEST_PATH } from '~/utils/urls'

// Site status notice. It uses the same endpoint and dismissal storage as Datatracker, so dismissals
// carry over. It MUST NOT auto-dismiss (WCAG 2.2.1).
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
      // Storage can be unavailable. The notice then shows again on the next load.
    }
  }
}

const { $api } = useNuxtApp()
const { data: latest, error } = useAsyncData('site-status', () => $api<Status>(STATUS_LATEST_PATH), { server: false })
logFailure(error, 'Could not load the site status')

// Immediate, because the notice component is created again when the layout changes.
watch(
  latest,
  (value) => {
    if (value?.hasMessage && value.id !== undefined && !dismissedIds().includes(value.id)) {
      status.value = value
      open.value = true
    }
  },
  { immediate: true }
)
</script>

<template>
  <ToastProvider :duration="Infinity" label="Site status">
    <ToastRoot
      v-if="status"
      :open="isOpen"
      :data-testid="`status-${status.id}`"
      class="rounded-md border border-edge-menu bg-bg-menu p-4 text-fg-default shadow-lg"
      @update:open="setStatusOpen">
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
import { useLocalStorage } from '@vueuse/core'
import { invariant } from 'es-toolkit'
import { z } from 'zod'
import { STATUS_LATEST_PATH } from '~/utils/urls'

// Site status notice. It uses the same endpoint and dismissal storage as Datatracker, so dismissals
// carry over. It MUST NOT auto-dismiss (WCAG 2.2.1).
// The endpoint is Datatracker's own, so it is not in the OpenAPI schema and its shape is stated here.
const activeStatusSchema = z.object({
  hasMessage: z.literal(true),
  id: z.number(),
  title: z.string(),
  body: z.string(),
  url: z.string(),
  date: z.string()
})
const statusSchema = z.discriminatedUnion('hasMessage', [z.object({ hasMessage: z.literal(false) }), activeStatusSchema])
type ActiveStatus = z.output<typeof activeStatusSchema>

const STORAGE_KEY = 'status-dismissed'
const status = ref<ActiveStatus | null>(null)
const isOpen = ref(false)

const dismissedStatusIdsSchema = z.array(z.number())

// Stored as a JSON array of ids, as Datatracker does. Anything else counts as nothing dismissed.
const parseDismissedStatusIds = (stored: string): number[] => {
  try {
    const result = dismissedStatusIdsSchema.safeParse(JSON.parse(stored))
    return result.success ? result.data : []
  } catch {
    return []
  }
}

// When storage is unavailable the notice shows again on the next load.
const dismissedStatusIds = useLocalStorage<number[]>(STORAGE_KEY, [], {
  serializer: { read: parseDismissedStatusIds, write: JSON.stringify }
})

const setStatusOpen = (value: boolean) => {
  isOpen.value = value
  if (value) {
    return
  }
  invariant(status.value, 'The notice closed without a status')
  dismissedStatusIds.value = [status.value.id, ...dismissedStatusIds.value]
}

const { $fetchAnon } = useNuxtApp()
const { data: latest, error } = useAsyncData('components/site/SiteStatus', () => $fetchAnon(STATUS_LATEST_PATH, { schema: statusSchema }), { server: false })
logFailure(error, 'Could not load the site status')

// Immediate, because the notice component is created again when the layout changes.
watch(
  latest,
  (value) => {
    if (!value?.hasMessage || dismissedStatusIds.value.includes(value.id)) {
      return
    }
    status.value = value
    isOpen.value = true
  },
  { immediate: true }
)
</script>

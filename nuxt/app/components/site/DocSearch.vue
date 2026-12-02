<script setup lang="ts">
import { ComboboxAnchor, ComboboxContent, ComboboxEmpty, ComboboxInput, ComboboxItem, ComboboxPortal, ComboboxRoot, ComboboxViewport } from 'reka-ui'

// WAI-ARIA combobox. Fetches suggestions from Django as the user types. Enter with no option
// highlighted runs the full search.
type Result = { id: number; url: string; text: string }

const query = ref('')
const results = ref<Result[]>([])
const open = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined

watch(query, (value) => {
  clearTimeout(timer)
  const term = value.trim()
  if (term.length < 2) {
    results.value = []
    open.value = false
    return
  }
  timer = setTimeout(async () => {
    try {
      results.value = await $fetch<Result[]>('/doc/select2search/document/all/', { query: { q: term } })
      open.value = true
    } catch (error) {
      console.error('Document search failed', error)
    }
  }, 250)
})

const choose = (url: string | undefined) => {
  if (url) {
    window.location.href = url
  }
}
const submit = () => {
  const term = query.value.trim()
  if (term) {
    window.location.href = `/doc/search/?name=${encodeURIComponent(term)}&rfcs=on&activedrafts=on&olddrafts=on`
  }
}
</script>

<template>
  <ComboboxRoot v-model:open="open" :ignore-filter="true" :open-on-focus="false" class="relative hidden md:block" @update:model-value="(item) => choose((item as Result | undefined)?.url)">
    <ComboboxAnchor>
      <ComboboxInput
        v-model="query"
        aria-label="Document search"
        placeholder="Document search"
        autocomplete="off"
        class="block w-full rounded-md border border-edge-strong bg-surface px-3 py-1.5 leading-normal text-fg"
        @keydown.enter="(event: KeyboardEvent) => { if (!(event.target as HTMLElement).getAttribute('aria-activedescendant')) { event.preventDefault(); submit() } }" />
    </ComboboxAnchor>
    <ComboboxPortal>
      <ComboboxContent class="z-30 mt-1 w-(--reka-combobox-trigger-width) rounded-md border border-menu-edge bg-menu py-1 shadow-lg">
        <ComboboxViewport class="max-h-96 overflow-y-auto">
          <ComboboxEmpty class="px-3 py-1 text-fg-muted">No results found</ComboboxEmpty>
          <ComboboxItem v-for="result in results" :key="result.id" :value="result" class="cursor-default px-3 py-1 text-fg data-[highlighted]:bg-surface-alt">
            {{ result.text }}
          </ComboboxItem>
        </ComboboxViewport>
      </ComboboxContent>
    </ComboboxPortal>
  </ComboboxRoot>
</template>

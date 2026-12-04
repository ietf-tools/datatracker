<template>
  <ComboboxRoot v-model:open="open" :ignore-filter="true" :open-on-focus="false" class="relative hidden md:block" @update:model-value="(item) => choose((item as Result | undefined)?.url)">
    <ComboboxAnchor>
      <ComboboxInput
        v-model="query"
        aria-label="Document search"
        placeholder="Document search"
        autocomplete="off"
        class="block w-full rounded-md border border-edge-strong bg-surface px-3 py-1.5 leading-normal text-fg"
        @keydown.capture="onKeydown" />
    </ComboboxAnchor>
    <ComboboxPortal>
      <ComboboxContent position="popper" side="bottom" align="start" :side-offset="4" class="z-30 w-(--reka-combobox-trigger-width) rounded-md border border-menu-edge bg-menu py-1 shadow-lg">
        <ComboboxViewport class="max-h-(--reka-combobox-content-available-height) overflow-y-auto">
          <ComboboxEmpty class="px-3 py-1 text-fg-muted">No results found</ComboboxEmpty>
          <ComboboxItem v-for="result in results" :key="result.id" :value="result" class="px-3 py-1 text-fg" :class="arrowed ? 'data-[highlighted]:bg-surface-alt' : 'outline-none hover:bg-surface-alt'">
            {{ result.text }}
          </ComboboxItem>
        </ComboboxViewport>
      </ComboboxContent>
    </ComboboxPortal>
  </ComboboxRoot>
</template>

<script setup lang="ts">
import { ComboboxAnchor, ComboboxContent, ComboboxEmpty, ComboboxInput, ComboboxItem, ComboboxPortal, ComboboxRoot, ComboboxViewport } from 'reka-ui'
import { DOC_SEARCH_SUGGESTIONS_PATH, docSearchUrl } from '~/utils/urls'

// WAI-ARIA combobox. Fetches suggestions from Django as the user types. Reka highlights the first
// suggestion when the list opens, so Enter selects a suggestion only after an arrow key has moved
// the highlight. Otherwise Enter runs the full search, as in Django.
type Result = { id: number; url: string; text: string }

const query = ref('')
const results = ref<Result[]>([])
const open = ref(false)
const arrowed = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined

watch(query, (value) => {
  arrowed.value = false
  clearTimeout(timer)
  const term = value.trim()
  if (term.length < 2) {
    results.value = []
    open.value = false
    return
  }
  timer = setTimeout(async () => {
    try {
      results.value = await $fetch<Result[]>(DOC_SEARCH_SUGGESTIONS_PATH, { query: { q: term } })
      open.value = true
    } catch (error) {
      console.error('Document search failed', error)
    }
  }, 250)
})

// Runs in the capture phase, so it runs before Reka's own keydown listeners. The first arrow key
// only makes the highlight visible, which Reka has already placed on the first suggestion.
const onKeydown = (event: KeyboardEvent) => {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    if (!arrowed.value) {
      event.preventDefault()
      event.stopImmediatePropagation()
    }
    arrowed.value = true
  } else if (event.key === 'Enter' && !arrowed.value) {
    event.preventDefault()
    event.stopImmediatePropagation()
    submit()
  }
}

const choose = (url: string | undefined) => {
  if (url) {
    navigateTo(url, { external: true })
  }
}
const submit = () => {
  const term = query.value.trim()
  if (term) {
    navigateTo(docSearchUrl(term), { external: true })
  }
}
</script>

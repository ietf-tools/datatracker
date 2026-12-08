<template>
  <ComboboxRoot v-model:open="isOpen" :ignore-filter="true" :open-on-focus="false" class="relative hidden md:block" @update:model-value="navigateToSuggestion">
    <ComboboxAnchor>
      <ComboboxInput
        v-model="query"
        aria-label="Document search"
        placeholder="Document search"
        autocomplete="off"
        class="block w-full rounded-md border border-edge-strong bg-bg-body px-3 py-1.5 leading-normal text-fg-default"
        @keydown.capture="interceptSearchKeydown" />
    </ComboboxAnchor>
    <ComboboxPortal>
      <ComboboxContent position="popper" side="bottom" align="start" :side-offset="4" class="z-30 w-(--reka-combobox-trigger-width) rounded-md border border-edge-menu bg-bg-menu py-1 shadow-lg">
        <ComboboxViewport class="max-h-(--reka-combobox-content-available-height) overflow-y-auto">
          <ComboboxEmpty class="px-3 py-1 text-fg-muted">No results found</ComboboxEmpty>
          <ComboboxItem v-for="result in results" :key="result.id" :value="result" class="px-3 py-1 text-fg-default" :class="isHighlightVisible ? 'data-[highlighted]:bg-bg-body-alt' : 'outline-none hover:bg-bg-body-alt'">
            {{ result.text }}
          </ComboboxItem>
        </ComboboxViewport>
      </ComboboxContent>
    </ComboboxPortal>
  </ComboboxRoot>
</template>

<script setup lang="ts">
import { ComboboxAnchor, ComboboxContent, ComboboxEmpty, ComboboxInput, ComboboxItem, ComboboxPortal, ComboboxRoot, ComboboxViewport } from 'reka-ui'
import { watchDebounced } from '@vueuse/core'
import { isNil } from 'es-toolkit'
import { z } from 'zod'
import { validateContract } from '~/api/validate'
import { DOC_SEARCH_SUGGESTIONS_PATH, buildDocSearchRelativeUrl } from '~/utils/urls'

// WAI-ARIA combobox. Fetches suggestions from Django as the user types. Reka highlights the first
// suggestion when the list opens, so Enter selects a suggestion only after an arrow key has moved
// the highlight. Otherwise Enter runs the full search, as in Django.
const resultSchema = z.object({ id: z.number(), url: z.string(), text: z.string() })
const resultsSchema = z.array(resultSchema)
type Result = z.output<typeof resultSchema>

const { $fetchAnon } = useNuxtApp()
const query = ref('')
const results = ref<Result[]>([])
const MIN_QUERY_LENGTH_CHARS = 2
const SUGGESTION_DEBOUNCE_MS = 250
const isOpen = ref(false)
const isHighlightVisible = ref(false)

watch(query, (value) => {
  isHighlightVisible.value = false
  if (value.trim().length >= MIN_QUERY_LENGTH_CHARS) {
    return
  }
  results.value = []
  isOpen.value = false
})

watchDebounced(
  query,
  async (value) => {
    const term = value.trim()
    if (term.length < MIN_QUERY_LENGTH_CHARS) {
      return
    }
    try {
      results.value = await $fetchAnon(DOC_SEARCH_SUGGESTIONS_PATH, { query: { q: term }, schema: resultsSchema })
      isOpen.value = true
    } catch (error) {
      console.error('Document search failed', error)
    }
  },
  { debounce: SUGGESTION_DEBOUNCE_MS }
)

// Runs in the capture phase, so it runs before Reka's own keydown listeners. The first arrow key
// only makes the highlight visible, which Reka has already placed on the first suggestion.
const interceptSearchKeydown = (event: KeyboardEvent) => {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    if (!isHighlightVisible.value) {
      event.preventDefault()
      event.stopImmediatePropagation()
    }
    isHighlightVisible.value = true
  } else if (event.key === 'Enter' && !isHighlightVisible.value) {
    event.preventDefault()
    event.stopImmediatePropagation()
    submitDocSearch()
  }
}

// Reka passes the selected value, which is one of the results, or undefined when the selection is cleared.
const navigateToSuggestion = (selected: unknown) => {
  if (isNil(selected)) {
    return
  }
  const suggestion = validateContract(resultSchema, selected, 'document search selection')
  navigateTo(suggestion.url, { external: true })
}
const submitDocSearch = () => {
  const term = query.value.trim()
  if (!term) {
    return
  }
  navigateTo(buildDocSearchRelativeUrl(term), { external: true })
}
</script>

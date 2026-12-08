<template>
  <form class="overflow-hidden rounded-md border border-edge-strong bg-bg-body" novalidate @submit.prevent="emit('submit')">
    <div class="grid gap-4 p-4 sm:p-6">
      <FormErrorSummary ref="summary" :items="errors" :level="summaryLevel" />
      <slot />
    </div>
    <div class="flex flex-wrap items-center gap-3 border-t border-edge-strong bg-bg-body-alt px-4 py-3 sm:px-6">
      <Button type="submit" variant="primary" :is-busy="isBusy">{{ submitLabel }}</Button>
      <StatusMessage :message="statusMessage" />
      <div class="ml-auto"><slot name="footer" /></div>
    </div>
  </form>
</template>

<script setup lang="ts">
import { SECTION_LEVEL, SUMMARY_LEVEL_BY_SECTION_LEVEL } from './sectionLevel'
import type FormErrorSummary from '~/components/form/FormErrorSummary.vue'
import type { SummaryItem } from '~/components/form/FormErrorSummary.vue'

// One form of a section. Every editable section MUST use it, so each section saves on its own and
// shows errors and status in the same places. The parent calls focusErrorSummary() after a failed save.
type Props = { submitLabel: string; isBusy?: boolean; statusMessage?: string; errors: SummaryItem[] }
defineProps<Props>()
const summaryLevel = SUMMARY_LEVEL_BY_SECTION_LEVEL[inject(SECTION_LEVEL, 2)]
const emit = defineEmits<{ submit: [] }>()

const summary = ref<InstanceType<typeof FormErrorSummary> | null>(null)
defineExpose({ focusErrorSummary: () => summary.value?.focusSummary() })
</script>

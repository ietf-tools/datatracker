<template>
  <form class="overflow-hidden rounded-md border border-edge-strong bg-surface" novalidate @submit.prevent="emit('submit')">
    <div class="grid gap-4 p-4 sm:p-6">
      <FormErrorSummary ref="summary" :items="errors" :level="summaryLevel" />
      <slot />
    </div>
    <div class="flex flex-wrap items-center gap-3 border-t border-edge-strong bg-surface-alt px-4 py-3 sm:px-6">
      <AppButton type="submit" variant="primary" :busy="busy">{{ submitLabel }}</AppButton>
      <StatusMessage :message="status" />
      <div class="ml-auto"><slot name="footer" /></div>
    </div>
  </form>
</template>

<script setup lang="ts">
import { SECTION_LEVEL } from './sectionLevel'
import type FormErrorSummary from '~/components/form/FormErrorSummary.vue'
import type { SummaryItem } from '~/components/form/FormErrorSummary.vue'

// One form of a section. Every editable section MUST use it, so each section saves on its own and
// shows errors and status in the same places. The parent calls focusErrors() after a failed save.
defineProps<{ submitLabel: string; busy?: boolean; status?: string; errors: SummaryItem[] }>()
const sectionLevel = inject(SECTION_LEVEL, 2)
const summaryLevel = sectionLevel === 2 ? 3 : 4
const emit = defineEmits<{ submit: [] }>()

const summary = ref<InstanceType<typeof FormErrorSummary> | null>(null)
defineExpose({ focusErrors: () => summary.value?.focus() })
</script>

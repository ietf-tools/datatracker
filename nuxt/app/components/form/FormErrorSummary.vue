<template>
  <div v-if="items.length" ref="root" role="alert" tabindex="-1" class="rounded-md border-2 border-fg-danger p-4">
    <component :is="`h${level}`" class="m-0 text-lg">There is a problem</component>
    <ul class="mt-2 mb-0 list-disc pl-6">
      <li v-for="item in items" :key="`${item.id}-${item.message}`">
        <a v-if="item.id" :href="`#${item.id}`" @click.prevent="focusFieldById(item.id)">{{ item.message }}</a>
        <template v-else>{{ item.message }}</template>
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import { invariant } from 'es-toolkit'
import type { HeadingLevel } from '~/components/layout/sectionLevel'

// Lists a form's errors and links each to its field. The form MUST call focusSummary() after a
// failed submit, so that screen readers announce the errors and keyboard users start at them.

export type SummaryItem = { id?: string; message: string }

type Props = { items: SummaryItem[]; level?: HeadingLevel }
withDefaults(defineProps<Props>(), { level: 3 })
const root = ref<HTMLElement | null>(null)

const focusFieldById = (id: string) => {
  const field = document.getElementById(id)
  invariant(field, `The error summary links to #${id}, which is not on the page`)
  field.focus()
}

defineExpose({
  focusSummary: async () => {
    await nextTick()
    root.value?.focus()
  }
})
</script>

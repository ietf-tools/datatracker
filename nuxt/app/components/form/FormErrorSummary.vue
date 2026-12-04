<template>
  <div v-if="items.length" ref="root" role="alert" tabindex="-1" class="rounded-md border-2 border-danger p-4">
    <component :is="`h${level}`" class="m-0 text-lg">There is a problem</component>
    <ul class="mt-2 mb-0 list-disc pl-6">
      <li v-for="item in items" :key="`${item.id}-${item.message}`">
        <a v-if="item.id" :href="`#${item.id}`" @click.prevent="focusField(item.id)">{{ item.message }}</a>
        <template v-else>{{ item.message }}</template>
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
// Lists a form's errors and links each to its field. The form MUST call focus() after a failed
// submit, so that screen readers announce the errors and keyboard users start at them.
export type SummaryItem = { id?: string; message: string }

withDefaults(defineProps<{ items: SummaryItem[]; level?: 3 | 4 }>(), { level: 3 })
const root = ref<HTMLElement | null>(null)

const focusField = (id: string) => document.getElementById(id)?.focus()

defineExpose({
  focus: async () => {
    await nextTick()
    root.value?.focus()
  }
})
</script>

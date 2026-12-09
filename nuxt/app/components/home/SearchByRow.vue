<template>
  <div class="grid items-center gap-2 sm:grid-cols-3">
    <div class="flex items-center gap-2">
      <input :id="`${id}-radio`" v-model="searchBy" type="radio" name="by" :value="value" class="size-4" />
      <label :id="`${id}-label`" :for="`${id}-radio`" class="font-bold">{{ label }}</label>
    </div>
    <div class="grid gap-2 sm:col-span-2 sm:grid-flow-col sm:auto-cols-fr">
      <slot :labelled-by="`${id}-label`" :select-search-by-option="() => (searchBy = value)" />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { SearchBy } from './searchBy'

// One "search by" choice: a radio button, its label, and the field or fields it applies to. The
// slot receives the label id (to name the fields) and a function that selects this radio.
type Props = { value: SearchBy; label: string }
defineProps<Props>()
const searchBy = defineModel<SearchBy>({ required: true })
const id = useId()
</script>

<template>
  <fieldset class="m-0 grid gap-2 border-0 p-0" :aria-describedby="hint ? `${id}-hint` : undefined">
    <legend class="mb-1 font-bold">{{ legend }}</legend>
    <p v-if="hint" :id="`${id}-hint`" class="m-0 text-sm text-fg-muted">{{ hint }}</p>
    <slot />
  </fieldset>
</template>

<script setup lang="ts">
// Related controls with one label, such as checkboxes. Use FormField for a single control.
type Props = { id: string; legend: string; hint?: string }
defineProps<Props>()
</script>

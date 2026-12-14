<template>
  <header class="mb-8">
    <h1 class="mt-3 mb-2 text-4xl">{{ title }}</h1>
    <p v-if="$slots.default" class="m-0 text-lg text-fg-muted"><slot /></p>
  </header>
</template>

<script setup lang="ts">
// The page's one h1, with an optional lead paragraph. Every page MUST use it.
type Props = { title: string }
defineProps<Props>()
</script>

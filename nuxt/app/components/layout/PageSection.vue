<template>
  <section :id="id" :aria-labelledby="`${id}-heading`" class="mb-12">
    <h2 :id="`${id}-heading`" class="mt-0 mb-1 text-2xl">{{ title }}</h2>
    <p v-if="description" class="mt-0 mb-4 text-fg-muted">{{ description }}</p>
    <slot />
  </section>
</template>

<script setup lang="ts">
// One topic of a page: a heading, an optional description and the content, which is usually a
// Card or FormCard. The id MUST match an entry in the page's SectionNav list.
defineProps<{ id: string; title: string; description?: string }>()
</script>

<template>
  <div role="status" class="flex justify-center py-12">
    <svg class="size-10 animate-spin text-fg-muted motion-reduce:animate-none" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="3" opacity="0.25" />
      <path d="M12 2a10 10 0 0 1 10 10" stroke="currentColor" stroke-width="3" stroke-linecap="round" />
    </svg>
    <span class="sr-only">{{ label }}</span>
  </div>
</template>

<script setup lang="ts">
// Centered progress indicator for content that loads in the browser. The label is read by screen
// readers. The animation stops when the person prefers reduced motion.
defineProps<{ label: string }>()
</script>

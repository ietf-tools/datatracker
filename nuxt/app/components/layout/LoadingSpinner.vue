<template>
  <div class="flex justify-center py-12" aria-hidden="true" data-spinner>
    <svg class="size-10 animate-spin text-fg-muted motion-reduce:animate-none" viewBox="0 0 24 24" fill="none">
      <circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="3" opacity="0.25" />
      <path d="M12 2a10 10 0 0 1 10 10" stroke="currentColor" stroke-width="3" stroke-linecap="round" />
    </svg>
  </div>
</template>

<script setup lang="ts">
// Centered progress indicator for content that loads in the browser. It is hidden from assistive
// technology. The page MUST announce the outcome with useAnnouncer().polite(), because the wait itself is not
// announced. The animation stops when the person prefers reduced motion.
</script>

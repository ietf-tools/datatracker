<template>
  <div class="lg:grid lg:grid-cols-5 lg:gap-8">
    <SectionNav :sections="sections" class="mb-8 lg:order-2 lg:col-span-1" />
    <div class="lg:order-1 lg:col-span-4">
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { SectionLink } from './SectionNav.vue'

// Use for a page of several independent sections, such as account settings. The `sections` list
// MUST name every PageSection on the page, in page order, with the same ids and titles. Below the
// `lg` breakpoint the list sits above the content as a disclosure.
type Props = { sections: SectionLink[] }
defineProps<Props>()
</script>

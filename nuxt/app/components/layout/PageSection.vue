<template>
  <section :id="id" :aria-labelledby="`${id}-heading`" :class="level === 2 ? 'mb-12' : 'mt-8'">
    <component :is="`h${level}`" :id="`${id}-heading`" :class="['mt-0 mb-1', level === 2 ? 'text-2xl' : 'text-xl']">{{ title }}</component>
    <p v-if="description" class="mt-0 mb-4 text-fg-muted">{{ description }}</p>
    <slot />
  </section>
</template>

<script setup lang="ts">
import { SECTION_LEVEL, type SectionLevel } from './sectionLevel'

// One topic of a page: a heading, an optional description and the content, which is usually a
// Card or FormCard. The id MUST match an entry in the page's SectionNav list. A subsection is a
// PageSection with level 3 inside the slot of a level 2 PageSection, and MUST be listed as a child
// of that section in the SectionNav list.
type Props = { id: string; title: string; description?: string; level?: SectionLevel }
const props = withDefaults(defineProps<Props>(), { level: 2 })

provide(SECTION_LEVEL, props.level)
</script>

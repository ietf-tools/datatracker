<template>
  <PageSection id="resources" title="External resources">
    <Card>
      <DescriptionList v-if="resources.length">
        <DescriptionItem v-for="resource in resources" :key="`${resource.name}-${resource.value}`" :term="resource.display_name || resource.name">
          <Anchor v-if="isLink(resource.value)" :href="resource.value">{{ resource.value }}</Anchor>
          <template v-else>{{ resource.value }}</template>
        </DescriptionItem>
      </DescriptionList>
      <p v-else class="m-0 italic">You have no external resources.</p>
      <p class="mt-4 mb-0"><LinkButton :href="editHref">Edit<span class="sr-only"> external resources</span></LinkButton></p>
    </Card>
  </PageSection>
</template>

<script setup lang="ts">
import type { ExternalResource } from '~/types/api'

defineProps<{ resources: ExternalResource[]; editHref: string }>()

const isLink = (value: string): boolean => /^https?:\/\//i.test(value)
</script>

<template>
  <PageSection :id="PROFILE_SECTIONS.resources.id" :title="PROFILE_SECTIONS.resources.title">
    <Card>
      <DescriptionList v-if="resources.length">
        <DescriptionItem v-for="resource in resources" :key="`${resource.name}-${resource.value}`" :term="resource.display_name || resource.name">
          <Anchor v-if="isHttpUrl(resource.value)" :href="resource.value">{{ resource.value }}</Anchor>
          <template v-else>{{ resource.value }}</template>
        </DescriptionItem>
      </DescriptionList>
      <p v-else class="m-0 italic">You have no external resources.</p>
      <p class="mt-4 mb-0"><LinkButton :href="editHref">Edit<span class="sr-only"> external resources</span></LinkButton></p>
    </Card>
  </PageSection>
</template>

<script setup lang="ts">
import { PROFILE_SECTIONS } from './sections'
import type { ExternalResource } from '~/types/api'

type Props = { resources: ExternalResource[]; editHref: string }
defineProps<Props>()

/** The start of an http or https URL. */
const HTTP_URL_START_PATTERN = /^https?:\/\//i

const isHttpUrl = (value: string): boolean => HTTP_URL_START_PATTERN.test(value)
</script>

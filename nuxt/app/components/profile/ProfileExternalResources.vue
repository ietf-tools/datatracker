<template>
  <section aria-labelledby="profile-resources-heading">
    <h2 id="profile-resources-heading" class="mt-12 mb-4 text-2xl">External resources</h2>
    <dl v-if="resources.length" class="mb-4 grid gap-x-4 gap-y-2 sm:grid-cols-4">
      <template v-for="resource in resources" :key="`${resource.name}-${resource.value}`">
        <dt class="font-bold">{{ resource.display_name || resource.name }}</dt>
        <dd class="m-0 sm:col-span-3">
          <a v-if="isLink(resource.value)" :href="resource.value">{{ resource.value }}</a>
          <template v-else>{{ resource.value }}</template>
        </dd>
      </template>
    </dl>
    <p v-else class="italic">You have no external resources.</p>
    <LinkButton :href="editHref">Edit<span class="sr-only"> external resources</span></LinkButton>
  </section>
</template>

<script setup lang="ts">
import type { ExternalResource } from '~/types/api'

defineProps<{ resources: ExternalResource[]; editHref: string }>()

const isLink = (value: string): boolean => /^https?:\/\//i.test(value)
</script>

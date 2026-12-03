<template>
  <SiteFrame>
    <PageHeader :title="heading" />
    <p>{{ message }}</p>
    <p><LinkButton :href="HOME_PATH">Go to the home page</LinkButton></p>
  </SiteFrame>
</template>

<script setup lang="ts">
import type { NuxtError } from '#app'
import { HOME_PATH } from '~/utils/urls'

// Replaces Nuxt's default error page, so errors keep the site header and footer. The link is a
// full page load, which also clears the error state.
const props = defineProps<{ error: NuxtError }>()

const notFound = computed(() => props.error.statusCode === 404)
const heading = computed(() => (notFound.value ? 'Page not found' : 'Something went wrong'))
const message = computed(() =>
  notFound.value ? 'There is no page at this address.' : 'The page could not be shown. Try again later.'
)

useSeoMeta({ title: () => heading.value, robots: 'noindex' })
</script>

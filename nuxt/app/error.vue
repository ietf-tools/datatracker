<template>
  <SiteFrame>
    <PageHeader :title="heading" />
    <p>{{ message }}</p>
    <p><LinkButton :href="HOME_PATH">Go to the home page</LinkButton></p>
  </SiteFrame>
</template>

<script setup lang="ts">
import type { NuxtError } from '#app'
import { HTTP_STATUS } from '~/utils/http'
import { HOME_PATH } from '~/utils/urls'

// Replaces Nuxt's default error page, so errors keep the site header and footer. The link is a
// full page load, which also clears the error state.
type Props = { error: NuxtError }
const props = defineProps<Props>()

const isNotFound = computed(() => props.error.statusCode === HTTP_STATUS.notFound)
const heading = computed(() => (isNotFound.value ? 'Page not found' : 'Something went wrong'))
const message = computed(() =>
  isNotFound.value ? 'There is no page at this address.' : 'The page could not be shown. Try again later.'
)

usePageHead({ title: heading, noindex: true })
</script>

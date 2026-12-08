<template>
  <div class="mx-auto max-w-4xl">
    <section class="py-12 text-center">
      <img :src="IETF_LOGO_PATH" alt="IETF logo" class="mx-auto h-auto w-full max-w-75 p-3 dark:hidden" />
      <img :src="IETF_LOGO_WHITE_PATH" alt="IETF logo" class="mx-auto hidden h-auto w-full max-w-75 p-3 dark:block" />
      <h1 class="mb-4 text-4xl">Datatracker</h1>
      <p>
        The IETF Datatracker is the day-to-day front-end to the IETF database for people who work on IETF standards.
        <br />
        It contains data about the documents, working groups, meetings, agendas, minutes, presentations, and more, of
        the IETF.
      </p>
      <p>The primary public face of the IETF is at <Anchor :href="IETF_URL">www.ietf.org</Anchor>.</p>
    </section>
    <section class="py-12">
      <DocumentSearchForm v-if="home" :options="home" />
      <p v-else-if="homeError" role="alert">The search form could not be loaded. Reload the page to try again.</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { homeResponseSchema } from '~/api/generated/zod.gen'
import { API_HOME_PATH, IETF_LOGO_PATH, IETF_LOGO_WHITE_PATH, IETF_URL } from '~/utils/urls'

// Choices for the search form. The server renders them, so the form is complete before JavaScript runs.
const { $fetchAnon } = useNuxtApp()
const { data: home, error: homeError } = await useAsyncData('pages/index', () => $fetchAnon(API_HOME_PATH, { schema: homeResponseSchema }), { server: true })

logFailure(homeError, 'Could not load the search options')

usePageHead({
  description: 'The IETF Datatracker is the day-to-day front end to the IETF database for people who work on IETF standards.'
})
</script>

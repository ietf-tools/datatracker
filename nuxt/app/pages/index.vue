<template>
  <div class="mx-auto max-w-4xl">
    <section class="py-12 text-center">
      <img :src="IETF_LOGO_SRC" alt="IETF logo" class="mx-auto h-auto w-full max-w-75 p-3 dark:hidden" />
      <img :src="IETF_LOGO_WHITE_SRC" alt="IETF logo" class="mx-auto hidden h-auto w-full max-w-75 p-3 dark:block" />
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
    </section>
  </div>
</template>

<script setup lang="ts">
import { IETF_LOGO_SRC, IETF_LOGO_WHITE_SRC, IETF_URL } from '~/utils/urls'
const { data: home } = await useHome()

useHead({
  title: 'IETF Datatracker',
  titleTemplate: null,
  meta: [
    {
      name: 'description',
      content: 'The IETF Datatracker is the day-to-day front end to the IETF database for people who work on IETF standards.'
    }
  ]
})
</script>

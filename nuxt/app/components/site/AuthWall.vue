<template>
  <LoadingSpinner v-if="!loaded" />
  <div v-else-if="!data" role="alert" class="mx-auto max-w-xl py-12 text-center">
    <h1 class="mb-4 text-3xl">Could not check your sign-in</h1>
    <p>The page could not find out whether you are signed in. Reload the page to try again.</p>
  </div>
  <div v-else-if="!data.authenticated" class="mx-auto max-w-xl py-12 text-center">
    <h1 class="mb-4 text-3xl">Sign in required</h1>
    <p>You need to sign in to see this page.</p>
    <p>
      <Anchor :href="signInHref">Sign in</Anchor>
      or
      <Anchor :href="HOME_PATH">go to the home page</Anchor>.
    </p>
  </div>
  <slot v-else />
  <!-- Vue cannot hydrate <noscript> children, so this is emitted as static HTML. -->
  <div v-html="noscriptNotice" />
</template>

<script setup lang="ts">
import { HOME_PATH, loginUrl } from '~/utils/urls'

// Shows the page only to a signed-in user. The server renders the same "checking" state for
// everyone, so the server render is identical for all users and caches can store it. The browser
// then reads the session from the per-user header data that the header already loads.
const { data, loaded } = useMyHeader()
const route = useRoute()
const signInHref = computed(() => loginUrl(route.fullPath))
const { polite } = useAnnouncer()
// The outcome of the check is announced. The signed-in case is announced by the page.
watch(loaded, () => {
  if (data.value && !data.value.authenticated) {
    polite('Sign in required')
  }
})
const noscriptNotice = '<noscript><p class="py-12 text-center">This page needs JavaScript.</p></noscript>'
</script>

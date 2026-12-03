<template>
  <NuxtLoadingIndicator />
  <NuxtRouteAnnouncer />
  <!-- A persistent live region. Pages announce the outcome of a wait with useAnnouncer().polite(). -->
  <NuxtAnnouncer />
  <NuxtLayout>
    <NuxtPage />
  </NuxtLayout>
</template>

<script setup lang="ts">
useHead({ titleTemplate: (title) => (title ? `${title} - Datatracker` : 'Datatracker') })
</script>

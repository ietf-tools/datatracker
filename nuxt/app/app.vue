<script setup lang="ts">
useHead({ titleTemplate: (title) => (title ? `${title} - Datatracker` : 'Datatracker') })
</script>

<template>
  <NuxtLoadingIndicator />
  <NuxtRouteAnnouncer />
  <NuxtLayout>
    <NuxtPage />
  </NuxtLayout>
</template>

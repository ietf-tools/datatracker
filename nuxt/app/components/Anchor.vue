<template>
  <NuxtLink :to="href" :external="!isNuxtRoute(href)"><slot /></NuxtLink>
</template>

<script setup lang="ts">
import { isNuxtRoute } from '~/utils/routes'

// NuxtLink navigates in the browser to routes Nuxt owns. For any other href it renders a plain
// anchor, because Django serves that route (see utils/routes.ts).
defineProps<{ href: string }>()
</script>

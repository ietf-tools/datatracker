<template>
  <NuxtLink v-if="!external && isNuxtRoute(href)" :to="href"><slot /></NuxtLink>
  <a v-else :href="href"><slot /></a>
</template>

<script setup lang="ts">
import { isNuxtRoute } from '~/utils/routes'

// NuxtLink for routes Nuxt owns, a plain anchor for everything else (see utils/routes.ts).
const props = defineProps<{ href: string }>()
const external = computed(() => /^[a-z][a-z0-9+.-]*:/i.test(props.href))
</script>

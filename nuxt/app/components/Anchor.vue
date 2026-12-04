<template>
  <NuxtLink :to="href" :external="!isNuxtRoute(href)" :rel="rel"><slot /></NuxtLink>
</template>

<script setup lang="ts">
import { isNuxtRoute } from '~/utils/routes'

// NuxtLink navigates in the browser to routes Nuxt owns. For any other href it renders a plain
// anchor, because Django serves that route (see utils/routes.ts). NuxtLink would add
// "noopener noreferrer" to off-site and new-tab links. This sets "noopener" only, so the IETF
// sites still receive the referrer. A caller can override it with its own rel.
const props = defineProps<{ href: string; rel?: string }>()
const rel = computed(() => props.rel ?? (/^[a-z][a-z0-9+.-]*:|^\/\//i.test(props.href) ? 'noopener' : undefined))
</script>

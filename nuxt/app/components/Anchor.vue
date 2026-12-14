<template>
  <NuxtLink :to="href" :external="!isNuxtOwnedHref(href)" :rel="rel"><slot /></NuxtLink>
</template>

<script setup lang="ts">
import { isNuxtOwnedHref } from '~/utils/routes'

// NuxtLink navigates in the browser to routes Nuxt owns. For any other href it renders a plain
// anchor, because Django serves that route (see utils/routes.ts). NuxtLink would add
// "noopener noreferrer" to off-site and new-tab links. This sets "noopener" only, so the IETF
// sites still receive the referrer. A caller can override it with its own rel.
type Props = { href: string; rel?: string }
const props = defineProps<Props>()

/** An href that starts with a URI scheme (`https:`, `mailto:`) or with `//`, so it leaves the site. */
const OFF_SITE_HREF_PATTERN = /^[a-z][a-z0-9+.-]*:|^\/\//i

const rel = computed(() => props.rel ?? (OFF_SITE_HREF_PATTERN.test(props.href) ? 'noopener' : undefined))
</script>

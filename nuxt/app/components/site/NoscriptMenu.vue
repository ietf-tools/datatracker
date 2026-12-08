<template>
  <!-- Vue cannot hydrate <noscript> children, so this is emitted as static HTML. -->
  <div v-html="noscriptMenu" />
</template>

<script setup lang="ts">
import { SITE_MENU_PATH } from '~/utils/urls'

// For visitors without JavaScript, an iframe lists every menu link (see pages/site-menu.vue).
// It is not part of the fixed header, so it cannot cover the page.
const noscriptMenu = `<noscript><iframe title="Site menu" src="${SITE_MENU_PATH}" class="h-64 w-full border-0"></iframe></noscript>`
</script>

<script setup lang="ts">
// Rendered inside a <noscript> iframe by the header, so visitors without JavaScript can reach
// every menu link. Anonymous links only.
definePageMeta({ layout: 'blank' })
const { data: site } = await useSite()
useHead({ title: 'Site menu', meta: [{ name: 'robots', content: 'noindex' }] })
</script>

<template>
  <nav aria-label="Site menu" class="p-3">
    <section v-for="node in site?.menu" :key="node.label">
      <h2 class="mb-1 text-lg">{{ node.label }}</h2>
      <MenuItems :nodes="node.children ?? []" />
    </section>
  </nav>
</template>

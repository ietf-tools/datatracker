<template>
  <nav aria-label="Site menu" class="p-3">
    <section v-for="node in site?.menu" :key="node.label">
      <h2 class="mb-1 text-lg">{{ node.label }}</h2>
      <MenuItems :nodes="node.children ?? []" />
    </section>
  </nav>
</template>

<script setup lang="ts">
// Loaded in the header <noscript> iframe. Lists every anonymous menu link for visitors without
// JavaScript.
definePageMeta({ layout: 'blank' })
const { data: site } = await useSite()
useHead({ title: 'Site menu', meta: [{ name: 'robots', content: 'noindex' }] })
</script>

<template>
  <Anchor :href="href" class="inline-block rounded-md border border-primary bg-primary px-3 py-1.5 leading-normal text-primary-fg no-underline">
    <slot />
  </Anchor>
</template>

<script setup lang="ts">
// A link to another page that looks like a primary button.
defineProps<{ href: string }>()
</script>

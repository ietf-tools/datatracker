<template>
  <Anchor :href="href" class="inline-block rounded-md border border-bg-primary bg-bg-primary px-3 py-1.5 leading-normal text-fg-primary no-underline">
    <slot />
  </Anchor>
</template>

<script setup lang="ts">
// A link to another page that looks like a primary button.
type Props = { href: string }
defineProps<Props>()
</script>

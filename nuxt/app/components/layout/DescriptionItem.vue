<template>
  <div class="grid items-center gap-1 sm:flex sm:gap-4">
    <dt class="font-bold wrap-break-word sm:w-48 sm:shrink-0">{{ term }}</dt>
    <dd class="m-0 flex min-w-0 flex-wrap items-center gap-3"><slot /></dd>
  </div>
</template>

<script setup lang="ts">
// The term column has a fixed width, so terms and values line up across rows. A long term wraps.
type Props = { term: string }
defineProps<Props>()
</script>

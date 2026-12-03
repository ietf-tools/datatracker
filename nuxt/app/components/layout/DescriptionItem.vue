<template>
  <div class="grid items-center gap-1 sm:grid-cols-4 sm:gap-4">
    <dt class="font-bold">{{ term }}</dt>
    <dd class="m-0 flex flex-wrap items-center gap-3 sm:col-span-3"><slot /></dd>
  </div>
</template>

<script setup lang="ts">
defineProps<{ term: string }>()
</script>

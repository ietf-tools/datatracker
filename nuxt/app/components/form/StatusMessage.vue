<template>
  <p role="status" :class="['m-0', message ? 'font-bold' : '']">{{ message }}</p>
</template>

<script setup lang="ts">
// A polite live region. It stays in the page, empty, so that a message put into it is announced.
type Props = { message?: string }
defineProps<Props>()
</script>

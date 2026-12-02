<script setup lang="ts">
// Without JavaScript the link goes to #main. With it, focus moves to the page heading so a screen
// reader announces where the reader has landed, without adding #main to the address.
const onClick = (event: MouseEvent) => {
  if (focusMain()) {
    event.preventDefault()
  }
}
</script>

<template>
  <a
    href="#main"
    class="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:border focus:border-edge-strong focus:bg-surface focus:px-3 focus:py-2 focus:text-fg"
    @click="onClick">
    Skip to main content
  </a>
</template>

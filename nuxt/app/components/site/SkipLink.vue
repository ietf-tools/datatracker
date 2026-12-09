<template>
  <a
    href="#main"
    class="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:border focus:border-edge-strong focus:bg-bg-body focus:px-3 focus:py-2 focus:text-fg-default"
    @click="focusMainHeadingOnClick">
    Skip to main content
  </a>
</template>

<script setup lang="ts">
// Without JavaScript the link navigates to #main. With JavaScript it focuses the main heading,
// which screen readers announce, and leaves the URL unchanged.
const focusMainHeadingOnClick = (event: MouseEvent) => {
  if (!focusMain()) {
    return
  }
  event.preventDefault()
}
</script>

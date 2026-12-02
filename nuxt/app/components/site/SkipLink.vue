<template>
  <a
    href="#main"
    class="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:border focus:border-edge-strong focus:bg-surface focus:px-3 focus:py-2 focus:text-fg"
    @click="onClick">
    Skip to main content
  </a>
</template>

<script setup lang="ts">
// Without JavaScript the link navigates to #main. With JavaScript it focuses the main heading,
// which screen readers announce, and leaves the URL unchanged.
const onClick = (event: MouseEvent) => {
  if (focusMain()) {
    event.preventDefault()
  }
}
</script>

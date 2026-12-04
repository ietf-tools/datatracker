<template>
  <div :class="['grid gap-3 rounded-md border-2 p-4', variants[variant]]">
    <slot />
  </div>
</template>

<script setup lang="ts">
// Supporting text that is not part of a form, such as eligibility rules. The text keeps the page
// foreground color, so contrast is the same as for body text in both themes.
withDefaults(defineProps<{ variant?: 'info' | 'danger' }>(), { variant: 'info' })

const variants = {
  info: 'border-edge-strong bg-surface-alt',
  danger: 'border-danger bg-surface'
}
</script>

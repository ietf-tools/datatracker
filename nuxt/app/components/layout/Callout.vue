<template>
  <div :class="['grid gap-3 rounded-md border-2 p-4', classByVariant[variant]]">
    <slot />
  </div>
</template>

<script setup lang="ts">
// Supporting text that is not part of a form, such as eligibility rules. The text keeps the page
// foreground color, so contrast is the same as for body text in both themes.
type Variant = 'info' | 'danger'
type Props = { variant?: Variant }
withDefaults(defineProps<Props>(), { variant: 'info' })

const classByVariant: Record<Variant, string> = {
  info: 'border-edge-strong bg-bg-body-alt',
  danger: 'border-fg-danger bg-bg-body'
}
</script>

<template>
  <button :type="type" :disabled="busy" :aria-busy="busy || undefined" :class="[base, variants[variant]]">
    <slot />
  </button>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{ type?: 'button' | 'submit' | 'reset'; variant?: 'primary' | 'secondary'; busy?: boolean }>(),
  { type: 'button', variant: 'secondary', busy: false }
)

const base = 'rounded-md border px-3 py-1.5 leading-normal disabled:opacity-60'
const variants = {
  primary: 'border-primary bg-primary text-primary-fg',
  secondary: 'border-edge-strong bg-surface text-fg'
}
</script>

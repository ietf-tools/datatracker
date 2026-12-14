<template>
  <button :type="type" :disabled="isBusy" :aria-busy="isBusy || undefined" :class="[baseClass, classByVariant[variant]]">
    <slot />
  </button>
</template>

<script setup lang="ts">
type Variant = 'primary' | 'secondary'
type Props = { type?: 'button' | 'submit' | 'reset'; variant?: Variant; isBusy?: boolean }
withDefaults(
  defineProps<Props>(),
  { type: 'button', variant: 'secondary', isBusy: false }
)

const baseClass = 'rounded-md border px-3 py-1.5 leading-normal disabled:opacity-60'
const classByVariant: Record<Variant, string> = {
  primary: 'border-bg-primary bg-bg-primary text-fg-primary',
  secondary: 'border-edge-strong bg-bg-body text-fg-default'
}
</script>

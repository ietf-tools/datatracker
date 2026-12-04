<template>
  <div class="grid gap-1">
    <label :for="id" class="font-bold">{{ label }}</label>
    <p v-if="hint" :id="hintId" class="m-0 text-sm text-fg-muted">{{ hint }}</p>
    <slot :described-by="describedBy" :invalid="invalid" />
    <p v-if="invalid" :id="errorId" class="m-0 text-sm text-danger">
      <span class="font-bold">Error:</span> {{ errors?.join(' ') }}
    </p>
  </div>
</template>

<script setup lang="ts">
// A label, optional hint and error text around one control. The parent chooses the control's id, so
// that the error summary can link to it. The slot receives the attributes that tie the control to
// the hint and the error.
const props = defineProps<{ id: string; label: string; hint?: string; errors?: string[] }>()

const hintId = computed(() => `${props.id}-hint`)
const errorId = computed(() => `${props.id}-error`)
const invalid = computed(() => Boolean(props.errors?.length))
const describedBy = computed(() => {
  const ids = []
  if (props.hint) ids.push(hintId.value)
  if (invalid.value) ids.push(errorId.value)
  return ids.length ? ids.join(' ') : undefined
})
</script>

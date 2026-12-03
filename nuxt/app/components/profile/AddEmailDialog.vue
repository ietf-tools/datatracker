<template>
  <DialogRoot v-model:open="open">
    <DialogTrigger as-child>
      <AppButton variant="primary" class="align-baseline text-sm">Add another email address</AppButton>
    </DialogTrigger>
    <DialogPortal>
      <DialogOverlay class="fixed inset-0 z-40 bg-black/50" />
      <DialogContent
        class="fixed top-1/2 left-1/2 z-50 max-h-[90vh] w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-md border border-edge bg-surface p-6 text-fg"
      >
        <DialogTitle class="mt-0 mb-4 text-xl">Add an email address</DialogTitle>
        <DialogDescription class="mb-4">
          A confirmation email will be sent to each address. To add an address that cannot be confirmed this way, contact
          the secretariat.
        </DialogDescription>
        <p v-if="sent.length" role="status" class="font-bold">
          A confirmation email has been sent to {{ sent.join(', ') }}. The address is added after you click the link in
          the email.
        </p>
        <form v-else class="grid gap-3" novalidate @submit.prevent="send">
          <FormErrorSummary ref="summary" :items="summaryItems" />
          <FormField
            v-for="(_, index) in addresses"
            :id="`new-email-${index}`"
            :key="index"
            :label="`Email address ${index + 1}`"
            :errors="index === 0 ? fieldErrors : undefined"
          >
            <template #default="{ describedBy, invalid }">
              <input
                :id="`new-email-${index}`"
                v-model="addresses[index]"
                type="email"
                autocomplete="email"
                :aria-describedby="describedBy"
                :aria-invalid="invalid || undefined"
                class="rounded-md border border-edge-strong bg-surface px-3 py-1.5 text-fg"
              />
            </template>
          </FormField>
          <div>
            <AppButton @click="addRow">Add another email</AppButton>
          </div>
          <div class="flex justify-end gap-3">
            <DialogClose as-child>
              <AppButton>Cancel</AppButton>
            </DialogClose>
            <AppButton type="submit" variant="primary" :busy="sending">Send confirmation email</AppButton>
          </div>
        </form>
        <div v-if="sent.length" class="mt-4 flex justify-end">
          <DialogClose as-child>
            <AppButton variant="primary">Close</AppButton>
          </DialogClose>
        </div>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>

<script setup lang="ts">
import { DialogClose, DialogContent, DialogDescription, DialogOverlay, DialogPortal, DialogRoot, DialogTitle, DialogTrigger } from 'reka-ui'
import type FormErrorSummary from '~/components/form/FormErrorSummary.vue'
import type { SummaryItem } from '~/components/form/FormErrorSummary.vue'
import type { ApiErrorItem } from '~/utils/apiErrors'

const { requestNewEmails } = useProfileApi()
const open = ref(false)
const summary = ref<InstanceType<typeof FormErrorSummary> | null>(null)
const addresses = ref<string[]>([''])
const sent = ref<string[]>([])
const sending = ref(false)
const errors = ref<ApiErrorItem[]>([])

// Each opening starts with a clean form.
watch(open, (isOpen) => {
  if (isOpen) {
    addresses.value = ['']
    sent.value = []
    errors.value = []
  }
})

const fieldErrors = computed(() => errors.value.map((item) => item.detail))
const summaryItems = computed<SummaryItem[]>(() => errors.value.map((item) => ({ id: 'new-email-0', message: item.detail })))

const addRow = async () => {
  addresses.value.push('')
  await nextTick()
  document.getElementById(`new-email-${addresses.value.length - 1}`)?.focus()
}

const send = async () => {
  const filled = addresses.value.map((address) => address.trim()).filter(Boolean)
  sending.value = true
  errors.value = []
  const result = await requestNewEmails(filled)
  sending.value = false
  if (!result.ok) {
    errors.value = result.errors
    await summary.value?.focus()
    return
  }
  sent.value = result.data.requested
}
</script>

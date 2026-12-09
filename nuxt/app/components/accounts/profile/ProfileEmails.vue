<template>
  <PageSection
    :id="PROFILE_SECTIONS.emails.id"
    :title="PROFILE_SECTIONS.emails.title"
    description="Mail from the datatracker goes to your primary address. Addresses marked active can receive mail. Clear the box for addresses that no longer work or that you do not want mail sent to. Linking more addresses to your account ensures that all I-Ds you have published using different addresses are shown against your account."
  >
    <FormCard ref="card" submit-label="Save email changes" :is-busy="isSaving" :status-message="statusMessage" :errors="summaryItems" @submit="submitEmailsForm">
      <div class="overflow-x-auto">
        <table class="w-full border-collapse">
          <thead>
            <tr class="border-b border-edge-strong text-left">
              <th scope="col" class="p-2 text-center">Primary</th>
              <th scope="col" class="p-2 text-center">Active</th>
              <th scope="col" class="p-2">Address</th>
              <th scope="col" class="p-2">Origin</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="email in addressed" :key="email.address" class="border-b border-edge-default">
              <td class="p-2 text-center">
                <input
                  :id="email.address === firstAddress ? PRIMARY_EMAIL_FIELD_ID : undefined"
                  v-model="primary"
                  type="radio"
                  name="primary_email_address"
                  :value="email.address"
                  :aria-label="`Primary email ${email.address}`"
                  class="size-4"
                />
              </td>
              <td class="p-2 text-center">
                <input v-model="active" type="checkbox" :value="email.address" :aria-label="`Active email ${email.address}`" class="size-4" />
              </td>
              <td class="p-2" :class="active.includes(email.address) ? 'text-fg-default' : 'text-fg-danger line-through'">
                {{ email.address }}
              </td>
              <td class="p-2">{{ email.origin || '(unknown)' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <template #footer>
        <p class="m-0 flex flex-wrap items-center gap-2">
          Email addresses cannot be deleted, only deactivated.
          <AddEmailDialog />
        </p>
      </template>
    </FormCard>
    <slot />
  </PageSection>
</template>

<script setup lang="ts">
import { invariant } from 'es-toolkit'
import { PROFILE_SECTIONS } from './sections'
import type { EmailsRequest, ProfileEmail } from '~/types/api'
import { findFieldId, type ApiErrorItem } from '~/utils/apiErrors'
import type FormCard from '~/components/layout/FormCard.vue'
import type { SummaryItem } from '~/components/form/FormErrorSummary.vue'

type Props = { emails: ProfileEmail[] }
const props = defineProps<Props>()
const emit = defineEmits<{ saved: [emails: ProfileEmail[]] }>()

const { saveEmails } = useProfileWriters()
const card = ref<InstanceType<typeof FormCard> | null>(null)
const primary = ref<string | undefined>(undefined)
const active = ref<string[]>([])
const isSaving = ref(false)
const statusMessage = ref('')
const errors = ref<ApiErrorItem[]>([])

// The API schema marks the address optional. Every real email has one.
const addressed = computed(() => props.emails.filter((email): email is ProfileEmail & { address: string } => Boolean(email.address)))
const firstAddress = computed(() => addressed.value[0]?.address)

const resetEmailsForm = (emails: ProfileEmail[]) => {
  primary.value = emails.find((email) => email.primary)?.address
  active.value = emails.flatMap((email) => (email.active && email.address ? [email.address] : []))
}
watch(() => props.emails, resetEmailsForm, { immediate: true })

// Both fields link to the first radio button, the first control of the form.
const PRIMARY_EMAIL_FIELD_ID = 'emails-primary'
const fieldIds: Record<keyof EmailsRequest, string> = {
  primary_email_address: PRIMARY_EMAIL_FIELD_ID,
  active_email_addresses: PRIMARY_EMAIL_FIELD_ID
}
const MISSING_PRIMARY_ERROR: ApiErrorItem = { attr: 'primary_email_address', code: 'required', detail: 'Choose a primary email address.' }
const summaryItems = computed<SummaryItem[]>(() => errors.value.map((item) => ({ id: findFieldId(fieldIds, item.attr), message: item.detail })))

const submitEmailsForm = async () => {
  isSaving.value = true
  statusMessage.value = ''
  errors.value = []
  if (primary.value === undefined) {
    errors.value = [MISSING_PRIMARY_ERROR]
    isSaving.value = false
    invariant(card.value, 'The form card is not mounted')
    await card.value.focusErrorSummary()
    return
  }
  const result = await saveEmails({ primary_email_address: primary.value, active_email_addresses: active.value })
  isSaving.value = false
  if (!result.ok) {
    errors.value = result.errors
    invariant(card.value, 'The form card is not mounted')
    await card.value.focusErrorSummary()
    return
  }
  emit('saved', result.data.emails)
  statusMessage.value = 'Email changes saved.'
}

</script>

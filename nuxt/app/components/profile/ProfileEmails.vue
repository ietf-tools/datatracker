<template>
  <section aria-labelledby="profile-emails-heading">
    <h2 id="profile-emails-heading" class="mt-12 mb-4 text-2xl">Email addresses</h2>
    <p>
      Mail from the datatracker goes to your <b>primary</b> address. Addresses marked <b>active</b> can receive mail.
      Clear the box for addresses that no longer work or that you do not want mail sent to. Linking more addresses to
      your account ensures that all I-Ds you have published using different addresses are shown against your account.
    </p>
    <form class="grid gap-4" novalidate @submit.prevent="save">
      <FormErrorSummary ref="summary" :items="summaryItems" />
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
            <tr v-for="email in addressed" :key="email.address" class="border-b border-edge">
              <td class="p-2 text-center">
                <input
                  :id="email.address === firstAddress ? 'emails-primary' : undefined"
                  v-model="primary"
                  type="radio"
                  name="primary_email"
                  :value="email.address"
                  :aria-label="`Primary email ${email.address}`"
                  class="size-4"
                />
              </td>
              <td class="p-2 text-center">
                <input
                  v-model="active"
                  type="checkbox"
                  :value="email.address"
                  :aria-label="`Active email ${email.address}`"
                  class="size-4"
                />
              </td>
              <td class="p-2" :class="active.includes(email.address) ? 'text-fg' : 'text-danger line-through'">
                {{ email.address }}
              </td>
              <td class="p-2">{{ email.origin || '(unknown)' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="flex flex-wrap items-center gap-3">
        <AppButton type="submit" variant="primary" :busy="saving">Save email changes</AppButton>
        <StatusMessage :message="status" />
      </div>
      <p class="m-0 text-sm text-fg-muted">
        Email addresses cannot be deleted, only deactivated.
        <AddEmailDialog />
      </p>
    </form>
  </section>
</template>

<script setup lang="ts">
import type { ProfileEmail } from '~/types/api'
import type { ApiErrorItem } from '~/utils/apiErrors'
import type FormErrorSummary from '~/components/form/FormErrorSummary.vue'
import type { SummaryItem } from '~/components/form/FormErrorSummary.vue'

const props = defineProps<{ emails: ProfileEmail[] }>()
const emit = defineEmits<{ saved: [emails: ProfileEmail[]] }>()

const { saveEmails } = useProfileApi()
const summary = ref<InstanceType<typeof FormErrorSummary> | null>(null)
const primary = ref('')
const active = ref<string[]>([])
const saving = ref(false)
const status = ref('')
const errors = ref<ApiErrorItem[]>([])

// The API schema marks the address optional. Every real email has one.
const addressed = computed(() => props.emails.filter((email): email is ProfileEmail & { address: string } => Boolean(email.address)))
const firstAddress = computed(() => addressed.value[0]?.address)

const reset = (emails: ProfileEmail[]) => {
  primary.value = emails.find((email) => email.primary)?.address ?? ''
  active.value = emails.filter((email) => email.active && email.address).map((email) => email.address as string)
}
watch(() => props.emails, reset, { immediate: true })

const fieldIds: Record<string, string> = { primary_email: 'emails-primary', active_emails: 'emails-primary' }
const summaryItems = computed<SummaryItem[]>(() =>
  errors.value.map((item) => ({ id: item.attr ? fieldIds[item.attr] : undefined, message: item.detail }))
)

const save = async () => {
  saving.value = true
  status.value = ''
  errors.value = []
  const result = await saveEmails({ primary_email: primary.value, active_emails: active.value })
  saving.value = false
  if (!result.ok) {
    errors.value = result.errors
    await summary.value?.focus()
    return
  }
  emit('saved', result.data.emails)
  status.value = 'Email changes saved.'
}

</script>

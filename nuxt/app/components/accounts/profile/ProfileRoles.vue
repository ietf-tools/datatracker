<template>
  <PageSection v-if="roles.length" :id="PROFILE_SECTIONS.roles.id" :title="PROFILE_SECTIONS.roles.title" :level="3" description="The address used for each of your roles.">
    <FormCard ref="card" submit-label="Save role emails" :is-busy="isSaving" :status-message="statusMessage" :errors="summaryItems" @submit="submitRolesForm">
      <FormField v-for="role in roles" :id="`role-${role.id}`" :key="role.id" :label="role.label" :hint="role.description">
        <template #default="{ describedBy }">
          <select :id="`role-${role.id}`" v-model="selected[role.id]" :aria-describedby="describedBy" :class="controlClass">
            <option v-for="choice in role.email_choices" :key="choice.value" :value="choice.value">{{ choice.label }}</option>
          </select>
        </template>
      </FormField>
    </FormCard>
  </PageSection>
</template>

<script setup lang="ts">
import { invariant } from 'es-toolkit'
import { PROFILE_SECTIONS } from './sections'
import type { ProfileRole } from '~/types/api'
import type { ApiErrorItem } from '~/utils/apiErrors'
import type FormCard from '~/components/layout/FormCard.vue'
import type { SummaryItem } from '~/components/form/FormErrorSummary.vue'

type Props = { roles: ProfileRole[] }
const props = defineProps<Props>()
const emit = defineEmits<{ saved: [roles: ProfileRole[]] }>()

const { saveRoles } = useProfileWriters()
const card = ref<InstanceType<typeof FormCard> | null>(null)
const selected = ref<Record<number, string>>({})
const isSaving = ref(false)
const statusMessage = ref('')
const errors = ref<ApiErrorItem[]>([])

watch(
  () => props.roles,
  (roles) => {
    selected.value = Object.fromEntries(roles.map((role) => [role.id, role.email_address]))
  },
  { immediate: true }
)

const summaryItems = computed<SummaryItem[]>(() => errors.value.map((item) => ({ message: item.detail })))

const submitRolesForm = async () => {
  isSaving.value = true
  statusMessage.value = ''
  errors.value = []
  const roles = props.roles.map((role) => {
    const emailAddress = selected.value[role.id]
    invariant(emailAddress, `No email address is selected for role ${role.id}`)
    return { id: role.id, email_address: emailAddress }
  })
  const result = await saveRoles({ roles })
  isSaving.value = false
  if (!result.ok) {
    errors.value = result.errors
    invariant(card.value, 'The form card is not mounted')
    await card.value.focusErrorSummary()
    return
  }
  emit('saved', result.data.roles)
  statusMessage.value = 'Role emails saved.'
}
</script>

<template>
  <PageSection v-if="roles.length" id="roles" title="Role emails" :level="3" description="The address used for each of your roles.">
    <FormCard ref="card" submit-label="Save role emails" :busy="saving" :status="status" :errors="summaryItems" @submit="save">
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
import type { ProfileRole } from '~/types/api'
import type { ApiErrorItem } from '~/utils/apiErrors'
import type FormCard from '~/components/layout/FormCard.vue'
import type { SummaryItem } from '~/components/form/FormErrorSummary.vue'

const props = defineProps<{ roles: ProfileRole[] }>()
const emit = defineEmits<{ saved: [roles: ProfileRole[]] }>()

const { saveRoles } = useProfileApi()
const card = ref<InstanceType<typeof FormCard> | null>(null)
const selected = ref<Record<number, string>>({})
const saving = ref(false)
const status = ref('')
const errors = ref<ApiErrorItem[]>([])

watch(
  () => props.roles,
  (roles) => {
    selected.value = Object.fromEntries(roles.map((role) => [role.id, role.email]))
  },
  { immediate: true }
)

const summaryItems = computed<SummaryItem[]>(() => errors.value.map((item) => ({ message: item.detail })))

const save = async () => {
  saving.value = true
  status.value = ''
  errors.value = []
  const roles = props.roles.map((role) => ({ id: role.id, email: selected.value[role.id] ?? role.email }))
  const result = await saveRoles({ roles })
  saving.value = false
  if (!result.ok) {
    errors.value = result.errors
    await card.value?.focusErrors()
    return
  }
  emit('saved', result.data.roles)
  status.value = 'Role emails saved.'
}
</script>

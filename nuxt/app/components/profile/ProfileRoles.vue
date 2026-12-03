<template>
  <section v-if="roles.length" aria-labelledby="profile-roles-heading">
    <h2 id="profile-roles-heading" class="mt-12 mb-4 text-2xl">Role emails</h2>
    <p>The address used for each of your roles.</p>
    <form class="grid gap-4" novalidate @submit.prevent="save">
      <FormErrorSummary ref="summary" :items="summaryItems" />
      <FormField v-for="role in roles" :id="`role-${role.id}`" :key="role.id" :label="role.label" :hint="role.description">
        <template #default="{ describedBy }">
          <select
            :id="`role-${role.id}`"
            v-model="selected[role.id]"
            :aria-describedby="describedBy"
            class="rounded-md border border-edge-strong bg-surface px-3 py-1.5 text-fg"
          >
            <option v-for="choice in role.email_choices" :key="choice.value" :value="choice.value">{{ choice.label }}</option>
          </select>
        </template>
      </FormField>
      <div class="flex flex-wrap items-center gap-3">
        <AppButton type="submit" variant="primary" :busy="saving">Save role emails</AppButton>
        <StatusMessage :message="status" />
      </div>
    </form>
  </section>
</template>

<script setup lang="ts">
import type { ProfileRole } from '~/types/api'
import type { ApiErrorItem } from '~/utils/apiErrors'
import type FormErrorSummary from '~/components/form/FormErrorSummary.vue'
import type { SummaryItem } from '~/components/form/FormErrorSummary.vue'

const props = defineProps<{ roles: ProfileRole[] }>()
const emit = defineEmits<{ saved: [roles: ProfileRole[]] }>()

const { saveRoles } = useProfileApi()
const summary = ref<InstanceType<typeof FormErrorSummary> | null>(null)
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
    await summary.value?.focus()
    return
  }
  emit('saved', result.data.roles)
  status.value = 'Role emails saved.'
}
</script>

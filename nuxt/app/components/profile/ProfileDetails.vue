<template>
  <PageSection
    id="details"
    title="Personal details"
    :description="`All of the data below ${details.photo_url ? 'and your photo ' : ''}may be openly published in Datatracker, Meetecho and other IT systems.`"
  >
    <FormCard ref="card" submit-label="Save personal details" :busy="saving" :status="status" :errors="summaryItems" @submit="save">
      <img v-if="details.photo_url" :src="details.photo_url" :alt="`Photo of ${details.name}`" class="h-32 w-auto justify-self-start rounded-md" />
      <FormField id="details-name" label="Full name" hint="Your name as you want it displayed" :errors="errorsFor(errors, 'name')">
        <template #default="{ describedBy, invalid }">
          <input id="details-name" v-model="form.name" type="text" autocomplete="name" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="controlClass" />
        </template>
      </FormField>
      <FormField id="details-plain" label="Plain name" hint="Name as used in conversation, if different" :errors="errorsFor(errors, 'plain')">
        <template #default="{ describedBy, invalid }">
          <input id="details-plain" v-model="form.plain" type="text" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="controlClass" />
        </template>
      </FormField>
      <FormField id="details-ascii" label="Name in Latin characters" hint="Leave blank when it is the same as the full name" :errors="errorsFor(errors, 'ascii')">
        <template #default="{ describedBy, invalid }">
          <input id="details-ascii" v-model="form.ascii" type="text" @blur="suggest" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="controlClass" />
        </template>
      </FormField>
      <FormField id="details-ascii-short" label="Short name in Latin characters" :errors="errorsFor(errors, 'ascii_short')">
        <template #default="{ describedBy, invalid }">
          <input id="details-ascii-short" v-model="form.ascii_short" type="text" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="controlClass" />
        </template>
      </FormField>
      <FieldGroup id="details-pronouns" legend="Pronouns">
        <label v-for="choice in details.pronoun_choices" :key="choice" class="flex items-center gap-2">
          <input v-model="form.pronouns_selectable" type="checkbox" :value="choice" class="size-4" />
          {{ choice }}
        </label>
        <FormField id="details-pronouns-freetext" label="Custom pronouns" :errors="errorsFor(errors, 'pronouns_freetext')">
          <template #default="{ describedBy, invalid }">
            <input id="details-pronouns-freetext" v-model="form.pronouns_freetext" type="text" maxlength="30" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="controlClass" />
          </template>
        </FormField>
      </FieldGroup>
      <FormField v-if="details.can_edit_biography" id="details-biography" label="Biography" :errors="errorsFor(errors, 'biography')">
        <template #default="{ describedBy, invalid }">
          <textarea id="details-biography" v-model="form.biography" rows="6" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="controlClass" />
        </template>
      </FormField>
    </FormCard>
  </PageSection>
</template>

<script setup lang="ts">
import type { ProfileDetails, ProfileDetailsRequest } from '~/types/api'
import { errorsFor, generalErrors, type ApiErrorItem } from '~/utils/apiErrors'
import type FormCard from '~/components/layout/FormCard.vue'
import type { SummaryItem } from '~/components/form/FormErrorSummary.vue'

const props = defineProps<{ details: ProfileDetails }>()
const emit = defineEmits<{ saved: [details: ProfileDetails] }>()

const { saveDetails, suggestAscii } = useProfileApi()
const card = ref<InstanceType<typeof FormCard> | null>(null)
const saving = ref(false)
const status = ref('')
const errors = ref<ApiErrorItem[]>([])

const form = reactive({
  name: '',
  plain: '',
  ascii: '',
  ascii_short: '',
  pronouns_selectable: [] as string[],
  pronouns_freetext: '',
  biography: ''
})

const reset = (details: ProfileDetails) => {
  form.name = details.name
  form.plain = details.plain
  form.ascii = details.ascii
  form.ascii_short = details.ascii_short ?? ''
  form.pronouns_selectable = [...details.pronouns_selectable]
  form.pronouns_freetext = details.pronouns_freetext ?? ''
  form.biography = details.biography
}
watch(() => props.details, reset, { immediate: true })

const knownFields = ['name', 'plain', 'ascii', 'ascii_short', 'pronouns_freetext', 'biography']
const fieldIds: Record<string, string> = {
  name: 'details-name',
  plain: 'details-plain',
  ascii: 'details-ascii',
  ascii_short: 'details-ascii-short',
  pronouns_freetext: 'details-pronouns-freetext',
  biography: 'details-biography'
}
const summaryItems = computed<SummaryItem[]>(() => [
  ...errors.value.filter((item) => item.attr && knownFields.includes(item.attr)).map((item) => ({ id: fieldIds[item.attr!], message: item.detail })),
  ...generalErrors(errors.value, knownFields).map((message) => ({ message }))
])

// A non-Latin name needs a Latin form. The server proposes one, and the person confirms it by saving again.
const suggest = async () => {
  if (form.ascii.trim() || !form.name.trim()) {
    return
  }
  const result = await suggestAscii(form.name)
  if (result.ok && result.data.differs) {
    form.ascii = result.data.ascii
  }
}

const save = async () => {
  saving.value = true
  status.value = ''
  errors.value = []
  const result = await saveDetails({
    name: form.name,
    plain: form.plain,
    ascii: form.ascii,
    ascii_short: form.ascii_short || null,
    pronouns_selectable: form.pronouns_selectable as ProfileDetailsRequest['pronouns_selectable'],
    pronouns_freetext: form.pronouns_freetext || null,
    ...(props.details.can_edit_biography ? { biography: form.biography } : {})
  })
  saving.value = false
  if (!result.ok) {
    errors.value = result.errors
    await card.value?.focusErrors()
    return
  }
  emit('saved', result.data)
  status.value = 'Personal details saved.'
}
</script>

<template>
  <PageSection
    :id="PROFILE_SECTIONS.details.id"
    :title="PROFILE_SECTIONS.details.title"
    :description="`All of the data below ${details.photo_url ? 'and your photo ' : ''}may be openly published in Datatracker, Meetecho and other IT systems.`"
  >
    <FormCard ref="card" submit-label="Save personal details" :is-busy="isSaving" :status-message="statusMessage" :errors="summaryItems" @submit="submitDetailsForm">
      <img v-if="details.photo_url" :src="details.photo_url" :alt="`Photo of ${details.name}`" class="h-32 w-auto justify-self-start rounded-md" />
      <FormField :id="fieldIds.name" label="Full name" hint="Your name as you want it displayed" :errors="listFieldErrors('name')">
        <template #default="{ describedBy, isInvalid }">
          <input :id="fieldIds.name" v-model="form.name" type="text" autocomplete="name" :aria-describedby="describedBy" :aria-invalid="isInvalid || undefined" :class="controlClass" />
        </template>
      </FormField>
      <FormField :id="fieldIds.plain" label="Plain name" hint="Name as used in conversation, if different" :errors="listFieldErrors('plain')">
        <template #default="{ describedBy, isInvalid }">
          <input :id="fieldIds.plain" v-model="form.plain" type="text" :aria-describedby="describedBy" :aria-invalid="isInvalid || undefined" :class="controlClass" />
        </template>
      </FormField>
      <FormField :id="fieldIds.ascii" label="Name in Latin characters" hint="Leave blank when it is the same as the full name" :errors="listFieldErrors('ascii')">
        <template #default="{ describedBy, isInvalid }">
          <input :id="fieldIds.ascii" v-model="form.ascii" type="text" @blur="fillAsciiNameSuggestion" :aria-describedby="describedBy" :aria-invalid="isInvalid || undefined" :class="controlClass" />
        </template>
      </FormField>
      <FormField :id="fieldIds.ascii_short" label="Short name in Latin characters" :errors="listFieldErrors('ascii_short')">
        <template #default="{ describedBy, isInvalid }">
          <input :id="fieldIds.ascii_short" v-model="form.ascii_short" type="text" :aria-describedby="describedBy" :aria-invalid="isInvalid || undefined" :class="controlClass" />
        </template>
      </FormField>
      <FieldGroup id="details-pronouns" legend="Pronouns">
        <label v-for="choice in details.pronoun_choices" :key="choice" class="flex items-center gap-2">
          <input v-model="form.pronouns_selectable" type="checkbox" :value="choice" class="size-4" />
          {{ choice }}
        </label>
        <FormField :id="fieldIds.pronouns_freetext" label="Custom pronouns" :errors="listFieldErrors('pronouns_freetext')">
          <template #default="{ describedBy, isInvalid }">
            <input :id="fieldIds.pronouns_freetext" v-model="form.pronouns_freetext" type="text" :maxlength="PRONOUNS_FREETEXT_MAX_LENGTH_CHARS" :aria-describedby="describedBy" :aria-invalid="isInvalid || undefined" :class="controlClass" />
          </template>
        </FormField>
      </FieldGroup>
      <FormField v-if="details.can_edit_biography" :id="fieldIds.biography" label="Biography" :errors="listFieldErrors('biography')">
        <template #default="{ describedBy, isInvalid }">
          <textarea :id="fieldIds.biography" v-model="form.biography" rows="6" :aria-describedby="describedBy" :aria-invalid="isInvalid || undefined" :class="controlClass" />
        </template>
      </FormField>
    </FormCard>
  </PageSection>
</template>

<script setup lang="ts">
import { invariant } from 'es-toolkit'
import { PROFILE_SECTIONS } from './sections'
import type { z } from 'zod'
import { pronounsSelectableEnumSchema } from '~/api/generated/zod.gen'
import type { ProfileDetails, ProfileDetailsRequest } from '~/types/api'
import { findFieldId, listFieldErrorMessages, listGeneralErrorMessages, type ApiErrorItem } from '~/utils/apiErrors'
import type FormCard from '~/components/layout/FormCard.vue'
import type { SummaryItem } from '~/components/form/FormErrorSummary.vue'

// The limit of Person.pronouns_freetext in Django, which the API also enforces.
const PRONOUNS_FREETEXT_MAX_LENGTH_CHARS = 30

type Props = { details: ProfileDetails }
const props = defineProps<Props>()
const emit = defineEmits<{ saved: [details: ProfileDetails] }>()

const { saveDetails, suggestAsciiName } = useProfileWriters()
const card = ref<InstanceType<typeof FormCard> | null>(null)
const isSaving = ref(false)
const statusMessage = ref('')
const errors = ref<ApiErrorItem[]>([])

const noPronouns: string[] = []
const form = reactive({
  name: '',
  plain: '',
  ascii: '',
  ascii_short: '',
  pronouns_selectable: noPronouns,
  pronouns_freetext: '',
  biography: ''
})

const resetDetailsForm = (details: ProfileDetails) => {
  form.name = details.name
  form.plain = details.plain
  form.ascii = details.ascii
  form.ascii_short = details.ascii_short ?? ''
  form.pronouns_selectable = [...details.pronouns_selectable]
  form.pronouns_freetext = details.pronouns_freetext ?? ''
  form.biography = details.biography
}
watch(() => props.details, resetDetailsForm, { immediate: true })

// The form fields that show their own errors, keyed by the API field name. The template takes each
// field's id from here. The key type means that a mistyped or removed API field fails the type check.
const fieldIds = {
  name: 'details-name',
  plain: 'details-plain',
  ascii: 'details-ascii',
  ascii_short: 'details-ascii-short',
  pronouns_freetext: 'details-pronouns-freetext',
  biography: 'details-biography'
} satisfies Partial<Record<keyof ProfileDetailsRequest, string>>
const listFieldErrors = (field: keyof typeof fieldIds) => listFieldErrorMessages(errors.value, field)
const knownFields = Object.keys(fieldIds)
const listFieldSummaryItems = (): SummaryItem[] => {
  const items: SummaryItem[] = []
  for (const item of errors.value) {
    const id = findFieldId(fieldIds, item.attr)
    if (!id) {
      continue
    }
    items.push({ id, message: item.detail })
  }
  return items
}
const summaryItems = computed<SummaryItem[]>(() => [
  ...listFieldSummaryItems(),
  ...listGeneralErrorMessages(errors.value, knownFields).map((message) => ({ message }))
])

// A non-Latin name needs a Latin form. The server proposes one, and the person confirms it by isSaving again.
const fillAsciiNameSuggestion = async () => {
  if (form.ascii.trim() || !form.name.trim()) {
    return
  }
  const result = await suggestAsciiName(form.name)
  if (!result.ok) {
    console.error('Could not suggest a name in Latin characters', result.errors)
    return
  }
  if (!result.data.differs_from_name) {
    return
  }
  form.ascii = result.data.ascii
}

// The form holds the strings that the API sent as choices. The request accepts only the known pronouns.
const isSelectablePronoun = (value: string): value is z.infer<typeof pronounsSelectableEnumSchema> =>
  pronounsSelectableEnumSchema.safeParse(value).success

const submitDetailsForm = async () => {
  isSaving.value = true
  statusMessage.value = ''
  errors.value = []
  const pronounsSelectable = form.pronouns_selectable.filter(isSelectablePronoun)
  if (pronounsSelectable.length !== form.pronouns_selectable.length) {
    // Saving would silently erase a choice that this page does not know, so it does not save.
    errors.value = [{ attr: null, code: 'unknown_pronouns', detail: 'One of your pronoun choices is not recognised. Reload the page and try again.' }]
    isSaving.value = false
    invariant(card.value, 'The form card is not mounted')
    await card.value.focusErrorSummary()
    return
  }
  const result = await saveDetails({
    name: form.name,
    plain: form.plain,
    ascii: form.ascii,
    ascii_short: form.ascii_short || null,
    pronouns_selectable: pronounsSelectable,
    pronouns_freetext: form.pronouns_freetext || null,
    ...(props.details.can_edit_biography ? { biography: form.biography } : {})
  })
  isSaving.value = false
  if (!result.ok) {
    errors.value = result.errors
    invariant(card.value, 'The form card is not mounted')
    await card.value.focusErrorSummary()
    return
  }
  emit('saved', result.data)
  statusMessage.value = 'Personal details saved.'
}
</script>

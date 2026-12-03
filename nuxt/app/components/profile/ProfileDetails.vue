<template>
  <section aria-labelledby="profile-details-heading">
    <h2 id="profile-details-heading" class="mt-12 mb-4 text-2xl">Personal details</h2>
    <p>
      All of the data below <template v-if="details.photo_url">and your photo </template>may be openly published in
      Datatracker, Meetecho and other IT systems.
    </p>
    <img v-if="details.photo_url" :src="details.photo_url" :alt="`Photo of ${details.name}`" class="mb-4 h-32 rounded-md" />
    <form class="grid gap-4" novalidate @submit.prevent="save">
      <FormErrorSummary ref="summary" :items="summaryItems" />
      <FormField id="details-name" label="Full name" hint="Your name as you want it displayed" :errors="errorsFor(errors, 'name')">
        <template #default="{ describedBy, invalid }">
          <input id="details-name" v-model="form.name" type="text" autocomplete="name" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="inputClass" />
        </template>
      </FormField>
      <FormField id="details-plain" label="Plain name" hint="Name as used in conversation, if different" :errors="errorsFor(errors, 'plain')">
        <template #default="{ describedBy, invalid }">
          <input id="details-plain" v-model="form.plain" type="text" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="inputClass" />
        </template>
      </FormField>
      <FormField id="details-ascii" label="Name in Latin characters" hint="Leave blank when it is the same as the full name" :errors="errorsFor(errors, 'ascii')">
        <template #default="{ describedBy, invalid }">
          <input id="details-ascii" v-model="form.ascii" type="text" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="inputClass" @blur="suggest" />
        </template>
      </FormField>
      <FormField id="details-ascii-short" label="Short name in Latin characters" :errors="errorsFor(errors, 'ascii_short')">
        <template #default="{ describedBy, invalid }">
          <input id="details-ascii-short" v-model="form.ascii_short" type="text" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="inputClass" />
        </template>
      </FormField>
      <fieldset class="grid gap-2 border-0 p-0" :aria-describedby="pronounsError ? 'details-pronouns-error' : undefined">
        <legend class="font-bold">Pronouns</legend>
        <label v-for="choice in details.pronoun_choices" :key="choice" class="flex items-center gap-2">
          <input v-model="form.pronouns_selectable" type="checkbox" :value="choice" class="size-4" />
          {{ choice }}
        </label>
        <FormField id="details-pronouns-freetext" label="Custom pronouns" :errors="errorsFor(errors, 'pronouns_freetext')">
          <template #default="{ describedBy, invalid }">
            <input id="details-pronouns-freetext" v-model="form.pronouns_freetext" type="text" maxlength="30" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="inputClass" />
          </template>
        </FormField>
      </fieldset>
      <FormField v-if="details.can_edit_biography" id="details-biography" label="Biography" :errors="errorsFor(errors, 'biography')">
        <template #default="{ describedBy, invalid }">
          <textarea id="details-biography" v-model="form.biography" rows="6" :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :class="inputClass" />
        </template>
      </FormField>
      <div class="flex flex-wrap items-center gap-3">
        <AppButton type="submit" variant="primary" :busy="saving">Save personal details</AppButton>
        <StatusMessage :message="status" />
      </div>
    </form>
  </section>
</template>

<script setup lang="ts">
import type { ProfileDetails, ProfileDetailsRequest } from '~/types/api'
import { errorsFor, generalErrors, type ApiErrorItem } from '~/utils/apiErrors'
import type FormErrorSummary from '~/components/form/FormErrorSummary.vue'
import type { SummaryItem } from '~/components/form/FormErrorSummary.vue'

const props = defineProps<{ details: ProfileDetails }>()
const emit = defineEmits<{ saved: [details: ProfileDetails] }>()

const { saveDetails, suggestAscii } = useProfileApi()
const summary = ref<InstanceType<typeof FormErrorSummary> | null>(null)
const saving = ref(false)
const status = ref('')
const errors = ref<ApiErrorItem[]>([])
const inputClass = 'rounded-md border border-edge-strong bg-surface px-3 py-1.5 text-fg'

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
const pronounsError = computed(() => errorsFor(errors.value, 'pronouns_selectable').length > 0)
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
    await summary.value?.focus()
    return
  }
  emit('saved', result.data)
  status.value = 'Personal details saved.'
}
</script>

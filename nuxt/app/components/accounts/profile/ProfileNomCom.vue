<template>
  <PageSection :id="PROFILE_SECTIONS.nomcom.id" :title="PROFILE_SECTIONS.nomcom.title">
    <Card class="grid gap-4">
      <DescriptionList>
        <DescriptionItem term="NomCom eligible">
          <span :class="isEligible ? 'font-bold' : 'font-bold text-fg-danger'">{{ isEligible ? 'Yes' : 'No' }}</span>
          <LinkButton v-if="volunteerState === 'can-volunteer'" :href="links.nomcom_volunteer_path">Volunteer</LinkButton>
        </DescriptionItem>
      </DescriptionList>
      <Callout>
        <p v-if="volunteerState === 'volunteered'" class="m-0">
          <span class="font-bold">You have volunteered for the {{ nomcom?.name }}.</span>
          To modify your volunteer status, contact the NomCom chair.
        </p>
        <template v-else>
          <p class="m-0">
            If you believe this calculation is incorrect, make sure you have added all the email addresses you
            registered for IETF meetings with to the list in the email addresses section above.
          </p>
          <p class="m-0">
            If you have done so and the calculation is still incorrect, please send a note to
            <Anchor :href="`mailto:${supportEmailAddress}`">{{ supportEmailAddress }}</Anchor>.
          </p>
          <p class="m-0">
            See <Anchor :href="links.rfc8713_path">RFC 8713</Anchor> for eligibility requirements. For the 2021 and 2022 NomComs, see also
            <Anchor :href="links.rfc9389_path">RFC 9389</Anchor>.
          </p>
        </template>
      </Callout>
    </Card>
  </PageSection>
</template>

<script setup lang="ts">
import { PROFILE_SECTIONS } from './sections'
import { invariant } from 'es-toolkit'
import type { NomComStatus, ProfileLinks } from '~/types/api'

type Props = { isEligible: boolean; nomcom: NomComStatus | null; links: ProfileLinks; supportEmailAddress: string }
const props = defineProps<Props>()

// `none` is a person with no NomCom to volunteer for, or one who may not volunteer. Both see the help text.
const volunteerState = computed<'can-volunteer' | 'volunteered' | 'none'>(() => {
  if (!props.nomcom) {
    return 'none'
  }
  const status = props.nomcom.volunteer_status
  switch (status) {
    case 'allow':
      return 'can-volunteer'
    case 'volunteered':
      return 'volunteered'
    case 'deny':
      return 'none'
    default:
      invariant(false, `Unknown volunteer status: ${String(status)}`)
  }
})
</script>

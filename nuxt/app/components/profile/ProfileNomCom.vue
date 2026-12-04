<template>
  <PageSection id="nomcom" title="NomCom">
    <Card class="grid gap-4">
      <DescriptionList>
        <DescriptionItem term="NomCom eligible">
          <span :class="eligible ? 'font-bold' : 'font-bold text-danger'">{{ eligible ? 'Yes' : 'No' }}</span>
          <LinkButton v-if="nomcom?.volunteer_status === 'allow'" :href="links.nomcom_volunteer">Volunteer</LinkButton>
        </DescriptionItem>
      </DescriptionList>
      <Callout>
        <p v-if="nomcom?.volunteer_status === 'volunteered'" class="m-0">
          <span class="font-bold">You have volunteered for the {{ nomcom.name }}.</span>
          To modify your volunteer status, contact the NomCom chair.
        </p>
        <template v-else>
          <p class="m-0">
            If you believe this calculation is incorrect, make sure you have added all the email addresses you
            registered for IETF meetings with to the list in the email addresses section above.
          </p>
          <p class="m-0">
            If you have done so and the calculation is still incorrect, please send a note to
            <Anchor :href="`mailto:${supportEmail}`">{{ supportEmail }}</Anchor>.
          </p>
          <p class="m-0">
            See <Anchor :href="links.rfc8713">RFC 8713</Anchor> for eligibility requirements. For the 2021 and 2022 NomComs, see also
            <Anchor :href="links.rfc9389">RFC 9389</Anchor>.
          </p>
        </template>
      </Callout>
    </Card>
  </PageSection>
</template>

<script setup lang="ts">
import type { NomComStatus, ProfileLinks } from '~/types/api'

defineProps<{ eligible: boolean; nomcom: NomComStatus | null; links: ProfileLinks; supportEmail: string }>()
</script>

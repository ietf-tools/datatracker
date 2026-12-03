<template>
  <section aria-labelledby="profile-nomcom-heading">
    <h2 id="profile-nomcom-heading" class="mt-12 mb-4 text-2xl">NomCom</h2>
    <p class="mb-4">
      <span class="font-bold">NomCom eligible: </span>
      <span :class="eligible ? 'font-bold' : 'text-danger'">{{ eligible ? 'Yes' : 'No' }}</span>
    </p>
    <p v-if="nomcom?.volunteer_status === 'allow'" class="mb-4">
      <LinkButton :href="links.nomcom_volunteer">Volunteer</LinkButton>
    </p>
    <div class="rounded-md border border-edge p-4">
      <p v-if="nomcom?.volunteer_status === 'volunteered'" class="m-0">
        <span class="font-bold">You have volunteered for the {{ nomcom.name }}.</span>
        To modify your volunteer status, contact the NomCom chair.
      </p>
      <template v-else>
        <p>
          If you believe this calculation is incorrect, make sure you have added all the email addresses you
          registered for IETF meetings with to the list in the email addresses section above.
        </p>
        <p>
          If you have done so and the calculation is still incorrect, please send a note to
          <a :href="`mailto:${supportEmail}`">{{ supportEmail }}</a>.
        </p>
        <p class="m-0">
          See <a :href="links.rfc8713">RFC 8713</a> for eligibility requirements. For the 2021 and 2022 NomComs, see also
          <a :href="links.rfc9389">RFC 9389</a>.
        </p>
      </template>
    </div>
  </section>
</template>

<script setup lang="ts">
import type { NomComStatus, ProfileLinks } from '~/types/api'

defineProps<{ eligible: boolean; nomcom: NomComStatus | null; links: ProfileLinks; supportEmail: string }>()
</script>

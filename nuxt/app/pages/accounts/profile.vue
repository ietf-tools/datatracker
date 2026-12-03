<template>
  <div>
    <h1>Your account</h1>
    <p v-if="loadError" role="alert">
      The profile could not be loaded. Reload the page to try again.
    </p>
    <p v-else-if="!profile" role="status">Loading your profile…</p>
    <template v-else>
      <ProfileSignIn :username="profile.username" :links="profile.links" />
      <ProfileEmails :emails="profile.emails" @saved="onEmailsSaved" />
      <ProfileRoles :roles="profile.roles" @saved="onRolesSaved" />
      <ProfileDetails :details="profile.person" @saved="onDetailsSaved" />
      <ProfileExternalResources :resources="profile.external_resources" :edit-href="profile.links.edit_external_resources" />
      <ProfileNomCom :eligible="profile.nomcom_eligible" :nomcom="profile.nomcom" :links="profile.links" :support-email="profile.support_email" />
    </template>
  </div>
</template>

<script setup lang="ts">
import type { ProfileDetails, ProfileEmail, ProfileRole } from '~/types/api'

// Behind the auth layout, so this component only renders in the browser for a signed-in user.
definePageMeta({ layout: 'auth', title: 'Your account' })

const { profile, loadError, load } = useProfile()
onMounted(load)

const onEmailsSaved = (emails: ProfileEmail[]) => {
  if (profile.value) profile.value = { ...profile.value, emails }
}
const onRolesSaved = (roles: ProfileRole[]) => {
  if (profile.value) profile.value = { ...profile.value, roles }
}
const onDetailsSaved = (person: ProfileDetails) => {
  if (profile.value) profile.value = { ...profile.value, person }
}
</script>

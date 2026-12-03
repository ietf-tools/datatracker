<template>
  <div>
    <PageHeader title="Your account" />
    <p v-if="loadError" role="alert">The profile could not be loaded. Reload the page to try again.</p>
    <p v-else-if="!profile" role="status">Loading your profile…</p>
    <PageSections v-else :sections="sections">
      <ProfileSignIn :username="profile.username" :links="profile.links" />
      <ProfileEmails :emails="profile.emails" @saved="onEmailsSaved" />
      <ProfileRoles :roles="profile.roles" @saved="onRolesSaved" />
      <ProfileDetails :details="profile.person" @saved="onDetailsSaved" />
      <ProfileExternalResources :resources="profile.external_resources" :edit-href="profile.links.edit_external_resources" />
      <ProfileNomCom :eligible="profile.nomcom_eligible" :nomcom="profile.nomcom" :links="profile.links" :support-email="profile.support_email" />
    </PageSections>
  </div>
</template>

<script setup lang="ts">
import type { ProfileDetails, ProfileEmail, ProfileRole } from '~/types/api'

// Behind the auth layout, so this component only renders in the browser for a signed-in user.
definePageMeta({ layout: 'auth', title: 'Your account' })

const { profile, loadError, load } = useProfile()
onMounted(load)

// Ids and titles MUST match the PageSection of each profile component, in page order.
const sections = computed(() => {
  const all = [
    { id: 'signin', title: 'Sign-in' },
    { id: 'emails', title: 'Email addresses' },
    { id: 'roles', title: 'Role emails' },
    { id: 'details', title: 'Personal details' },
    { id: 'resources', title: 'External resources' },
    { id: 'nomcom', title: 'NomCom' }
  ]
  const hasRoles = Boolean(profile.value?.roles.length)
  return all.filter((section) => hasRoles || section.id !== 'roles')
})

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

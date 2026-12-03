<template>
  <div>
    <!-- No header while loading, so this spinner is where the authwall's spinner was. -->
    <LoadingSpinner v-if="!profile && !loadError" />
    <template v-else>
      <PageHeader title="Your account" />
      <p v-if="loadError" role="alert">The profile could not be loaded. Reload the page to try again.</p>
      <PageSections v-else-if="profile" :sections="sections">
        <ProfileSignIn :username="profile.username" :links="profile.links" />
        <ProfileEmails :emails="profile.emails" @saved="onEmailsSaved">
          <ProfileRoles :roles="profile.roles" @saved="onRolesSaved" />
        </ProfileEmails>
        <ProfileDetails :details="profile.person" @saved="onDetailsSaved" />
        <ProfileExternalResources :resources="profile.external_resources" :edit-href="profile.links.edit_external_resources" />
        <ProfileNomCom :eligible="profile.nomcom_eligible" :nomcom="profile.nomcom" :links="profile.links" :support-email="profile.support_email" />
      </PageSections>
    </template>
  </div>
</template>

<script setup lang="ts">
import type { SectionLink } from '~/components/layout/SectionNav.vue'
import type { ProfileDetails, ProfileEmail, ProfileRole } from '~/types/api'

// Behind the auth layout, so this component only renders in the browser for a signed-in user.
definePageMeta({ layout: 'auth', title: 'Your account' })

const { profile, loadError, load } = useProfile()
const { polite } = useAnnouncer()
// Announces once, when the first load finishes. Later saves replace the profile and MUST NOT announce.
watch(
  () => Boolean(profile.value),
  (loaded) => {
    if (loaded) polite('Your account loaded')
  }
)
onMounted(load)

// Ids and titles MUST match the PageSection of each profile component, in page order. Role emails
// is a subsection of Email addresses, and only exists for a person who holds roles.
const sections = computed<SectionLink[]>(() => {
  const roles = profile.value?.roles.length ? [{ id: 'roles', title: 'Role emails' }] : []
  return [
    { id: 'signin', title: 'Sign-in' },
    { id: 'emails', title: 'Email addresses', children: roles },
    { id: 'details', title: 'Personal details' },
    { id: 'resources', title: 'External resources' },
    { id: 'nomcom', title: 'NomCom' }
  ]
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

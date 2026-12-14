<template>
  <div>
    <!-- No header while loading, so this spinner is where the authwall's spinner was. -->
    <LoadingSpinner v-if="!profile && !hasLoadError" />
    <template v-else>
      <PageHeader title="Your account" />
      <p v-if="hasLoadError" role="alert">The profile could not be loaded. Reload the page to try again.</p>
      <PageSections v-else-if="profile" :sections="sections">
        <ProfileSignIn :username="profile.username" :links="profile.links" />
        <ProfileEmails :emails="profile.emails" @saved="onEmailsSaved">
          <ProfileRoles :roles="profile.roles" @saved="onRolesSaved" />
        </ProfileEmails>
        <ProfileDetails :details="profile.person" @saved="onDetailsSaved" />
        <ProfileExternalResources :resources="profile.external_resources" :edit-href="profile.links.edit_external_resources_path" />
        <ProfileNomCom :is-eligible="profile.is_nomcom_eligible" :nomcom="profile.nomcom" :links="profile.links" :support-email-address="profile.support_email_address" />
      </PageSections>
    </template>
  </div>
</template>

<script setup lang="ts">
import { invariant } from 'es-toolkit'
import { profileResponseSchema } from '~/api/generated/zod.gen'
import type { SectionLink } from '~/components/layout/SectionNav.vue'
import { PROFILE_SECTIONS } from '~/components/accounts/profile/sections'
import type { ProfileDetails, ProfileEmail, ProfileRole } from '~/types/api'
import { API_PROFILE_PATH } from '~/utils/urls'

// Behind the auth layout, so this component only renders in the browser for a signed-in user.
definePageMeta({ layout: 'auth', title: 'Your account' })

// The profile is per-user, so it is fetched in the browser only.
const { $fetchMy } = useNuxtApp()
const { data: profile, error: profileError } = useAsyncData('pages/accounts/profile', () => $fetchMy(API_PROFILE_PATH, { schema: profileResponseSchema }), { server: false })
logFailure(profileError, 'Could not load the profile')
const hasLoadError = computed(() => Boolean(profileError.value))
const { polite } = useAnnouncer()
// Announces once, when the first load finishes. Later saves replace the profile and MUST NOT announce.
watch(
  () => Boolean(profile.value),
  (isLoaded) => {
    if (!isLoaded) {
      return
    }
    polite('Your account loaded')
  }
)

// In page order. Role emails is a subsection of Email addresses, and only exists for a person who holds roles.
const sections = computed<SectionLink[]>(() => [
  PROFILE_SECTIONS.signIn,
  { ...PROFILE_SECTIONS.emails, children: profile.value?.roles.length ? [PROFILE_SECTIONS.roles] : [] },
  PROFILE_SECTIONS.details,
  PROFILE_SECTIONS.resources,
  PROFILE_SECTIONS.nomcom
])

const onEmailsSaved = (emails: ProfileEmail[]) => {
  invariant(profile.value, 'A section saved before the profile loaded')
  profile.value = { ...profile.value, emails }
}
const onRolesSaved = (roles: ProfileRole[]) => {
  invariant(profile.value, 'A section saved before the profile loaded')
  profile.value = { ...profile.value, roles }
}
const onDetailsSaved = (person: ProfileDetails) => {
  invariant(profile.value, 'A section saved before the profile loaded')
  profile.value = { ...profile.value, person }
}
</script>

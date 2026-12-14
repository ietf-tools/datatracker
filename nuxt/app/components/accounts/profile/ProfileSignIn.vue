<template>
  <PageSection :id="PROFILE_SECTIONS.signIn.id" :title="PROFILE_SECTIONS.signIn.title">
    <Card>
      <DescriptionList>
        <DescriptionItem term="User name">
          {{ username }}
          <LinkButton :href="links.change_username_path">Edit<span class="sr-only"> user name</span></LinkButton>
        </DescriptionItem>
        <DescriptionItem term="Password">
          <LinkButton :href="links.change_password_path">Change password</LinkButton>
        </DescriptionItem>
      </DescriptionList>
    </Card>
  </PageSection>
</template>

<script setup lang="ts">
import { PROFILE_SECTIONS } from './sections'
import type { ProfileLinks } from '~/types/api'

type Props = { username: string; links: ProfileLinks }
defineProps<Props>()
</script>

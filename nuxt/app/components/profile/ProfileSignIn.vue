<template>
  <PageSection id="signin" title="Sign-in">
    <Card>
      <DescriptionList>
        <DescriptionItem term="User name">
          {{ username }}
          <LinkButton :href="links.change_username">Edit<span class="sr-only"> user name</span></LinkButton>
        </DescriptionItem>
        <DescriptionItem term="Password">
          <LinkButton :href="links.change_password">Change password</LinkButton>
        </DescriptionItem>
      </DescriptionList>
    </Card>
  </PageSection>
</template>

<script setup lang="ts">
import type { ProfileLinks } from '~/types/api'

defineProps<{ username: string; links: ProfileLinks }>()
</script>

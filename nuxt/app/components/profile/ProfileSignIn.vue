<template>
  <section aria-labelledby="profile-signin-heading">
    <h2 id="profile-signin-heading" class="mt-12 mb-4 text-2xl">Sign-in</h2>
    <dl class="m-0 grid items-center gap-x-4 gap-y-3 sm:grid-cols-4">
      <dt class="font-bold">User name</dt>
      <dd class="m-0 flex flex-wrap items-center gap-3 sm:col-span-3">
        {{ username }}
        <LinkButton :href="links.change_username">Edit<span class="sr-only"> user name</span></LinkButton>
      </dd>
      <dt class="font-bold">Password</dt>
      <dd class="m-0 sm:col-span-3">
        <LinkButton :href="links.change_password">Change password</LinkButton>
      </dd>
    </dl>
  </section>
</template>

<script setup lang="ts">
import type { ProfileLinks } from '~/types/api'

defineProps<{ username: string; links: ProfileLinks }>()
</script>

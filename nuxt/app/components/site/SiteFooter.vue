<template>
  <!-- Inline links separated by spaces, as in the Django footer, so wrapping and height match. -->
  <footer class="mt-12 border-t border-edge-default bg-bg-body-alt py-12 text-center print:hidden">
    <nav aria-label="Footer">
      <template v-for="link in footer?.links ?? []" :key="link.label">
        <Anchor v-if="link.href" :href="link.href" class="p-4">{{ link.label }}</Anchor>{{ ' ' }}
      </template>
    </nav>
    <div v-if="footer" class="py-3 text-sm text-fg-muted">
      <Anchor :href="ABOUT_PATH" class="mx-2 text-fg-muted">About IETF Datatracker</Anchor>{{ ' ' }}
      <span class="mx-2">Version {{ footer.version }}{{ footer.patch }}<template v-if="footer.branch"> ({{ footer.branch }} - {{ footer.git_hash.slice(0, 7) }})</template></span>{{ ' ' }}
      <Anchor :href="SYSTEM_STATUS_URL" target="_blank" class="mx-2 text-fg-muted">System Status<span class="sr-only"> (opens in a new tab)</span></Anchor>{{ ' ' }}
      <span class="mx-2 text-fg-danger">
        <BugIcon />
        Report a bug:
        <Anchor :href="BUG_REPORT_URL" target="_blank" class="text-fg-danger">GitHub<span class="sr-only"> (opens in a new tab)</span></Anchor>{{ ' ' }}
        <Anchor v-if="footer.bug_report_email_address" :href="`mailto:${footer.bug_report_email_address}`" class="text-fg-danger">Email</Anchor>
      </span>
    </div>
  </footer>
</template>

<script setup lang="ts">
import { ABOUT_PATH, SYSTEM_STATUS_URL, BUG_REPORT_URL } from '~/utils/urls'
const { data: site } = await useSiteMenuAndFooter()
const footer = computed(() => site.value?.footer)
</script>

<template>
  <!-- Inline links separated by spaces, as in the Django footer, so wrapping and height match. -->
  <footer class="mt-12 border-t border-edge bg-surface-alt py-12 text-center print:hidden">
    <nav aria-label="Footer">
      <template v-for="link in footer?.links ?? []" :key="link.label">
        <a v-if="link.href" :href="link.href" class="p-4">{{ link.label }}</a>{{ ' ' }}
      </template>
    </nav>
    <div v-if="footer" class="py-3 text-sm text-fg-muted">
      <a :href="ABOUT_PATH" class="mx-2 text-fg-muted">About IETF Datatracker</a>{{ ' ' }}
      <span class="mx-2">Version {{ footer.version }}{{ footer.patch }}<template v-if="footer.branch"> ({{ footer.branch }} - {{ footer.git_hash.slice(0, 7) }})</template></span>{{ ' ' }}
      <a :href="SYSTEM_STATUS_URL" target="_blank" rel="noopener" class="mx-2 text-fg-muted">System Status<span class="sr-only"> (opens in a new tab)</span></a>{{ ' ' }}
      <span class="mx-2 text-danger">
        <BugIcon />
        Report a bug:
        <a :href="BUG_REPORT_URL" target="_blank" rel="noopener" class="text-danger">GitHub<span class="sr-only"> (opens in a new tab)</span></a>{{ ' ' }}
        <a v-if="footer.bugreport_email" :href="`mailto:${footer.bugreport_email}`" class="text-danger">Email</a>
      </span>
    </div>
  </footer>
</template>

<script setup lang="ts">
import { ABOUT_PATH, SYSTEM_STATUS_URL, BUG_REPORT_URL } from '~/utils/urls'
const { data: site } = await useSite()
const footer = computed(() => site.value?.footer)
</script>

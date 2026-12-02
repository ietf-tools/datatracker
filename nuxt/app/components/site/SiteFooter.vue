<script setup lang="ts">
const { data: site } = await useSite()
const footer = computed(() => site.value?.footer)
</script>

<template>
  <footer class="mt-12 border-t border-edge bg-surface-alt px-3 py-12 text-center print:hidden">
    <nav aria-label="Footer">
      <ul class="m-0 flex list-none flex-wrap justify-center p-0">
        <li v-for="link in footer?.links ?? []" :key="link.label">
          <a v-if="link.href" :href="link.href" class="inline-block p-4">{{ link.label }}</a>
        </li>
      </ul>
    </nav>
    <p v-if="footer" class="m-0 py-3 text-sm text-fg-muted">
      <a href="/release/about" class="mx-2 text-fg-muted">About IETF Datatracker</a>
      <span class="mx-2">Version {{ footer.version }}{{ footer.patch }}<template v-if="footer.branch"> ({{ footer.branch }} - {{ footer.git_hash.slice(0, 7) }})</template></span>
      <a href="https://status.ietf.org" class="mx-2 text-fg-muted">System Status<span class="sr-only"> (opens in a new tab)</span></a>
      <span class="mx-2">
        Report a bug:
        <a href="https://github.com/ietf-tools/datatracker/issues/new/choose" class="text-fg-muted">GitHub<span class="sr-only"> (opens in a new tab)</span></a>
        <a v-if="footer.bugreport_email" :href="`mailto:${footer.bugreport_email}`" class="ml-1 text-fg-muted">Email</a>
      </span>
    </p>
  </footer>
</template>

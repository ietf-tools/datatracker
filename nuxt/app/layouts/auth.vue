<template>
  <SiteFrame>
    <AuthWall>
      <slot />
    </AuthWall>
  </SiteFrame>
</template>

<script setup lang="ts">
// The title comes from the route meta, because the page itself is not rendered on the server.
// Pages behind the authwall are per-user, so search engines must not index them.
const route = useRoute()
useHead({
  title: () => route.meta.title as string | undefined,
  meta: [{ name: 'robots', content: 'noindex' }]
})
</script>

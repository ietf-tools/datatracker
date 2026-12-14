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
usePageHead({ title: () => (typeof route.meta.title === 'string' ? route.meta.title : undefined), noindex: true })
</script>

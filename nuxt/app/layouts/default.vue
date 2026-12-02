<template>
  <div class="flex min-h-screen flex-col">
    <SkipLink />
    <SiteStatus />
    <SiteHeader />
    <main id="main" class="mx-auto mt-px w-full flex-1 px-3 pt-3">
      <slot />
    </main>
    <SiteFooter />
  </div>
</template>

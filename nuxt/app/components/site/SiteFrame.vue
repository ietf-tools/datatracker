<template>
  <div class="flex min-h-screen flex-col pt-(--header-offset)">
    <SkipLink />
    <SiteStatus />
    <SiteHeader />
    <NoscriptMenu />
    <main id="main" class="mx-auto w-full flex-1 px-3 pt-3">
      <slot />
    </main>
    <SiteFooter />
  </div>
</template>

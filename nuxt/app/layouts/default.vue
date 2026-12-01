<template>
  <div class="flex min-h-screen flex-col font-sans">
    <SiteHeader />
    <main class="mx-auto w-full max-w-5xl flex-1 px-4 py-6">
      <slot />
    </main>
    <SiteFooter />
  </div>
</template>

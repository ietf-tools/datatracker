<script setup lang="ts">
import type { MenuNode } from '~/types/menu'

// The header MUST NOT be fixed or sticky. A fixed header can obscure focused content (WCAG
// 2.4.11) and reduces viewport height at high zoom.
const { data: site } = await useSite()
const { data: mine, loaded, load } = useMyHeader()
const route = useRoute()

onMounted(load)

const menu = computed<MenuNode[]>(() => mergeMenuItems(site.value?.menu ?? [], mine.value?.items ?? {}))
// Signed-in users get a full replacement User menu, labelled with the username. Anonymous
// visitors get the anonymous menu.
const userNode = computed<MenuNode>(
  () => mine.value?.user_menu ?? mergeMenuItems(site.value ? [site.value.user_menu] : [], mine.value?.items ?? {})[0] ?? { label: 'User' }
)
const userLabel = computed(() => userNode.value.label)
// The server-rendered route is safe to use here, because shared caches key responses by URL.
const signInHref = computed(() => `/accounts/login/?next=${encodeURIComponent(route.fullPath)}`)

// User-specific controls are hidden until per-user data loads. This prevents layout shift and a
// Sign in flash. The noscript style shows them without JavaScript.
const pending = computed(() => !loaded.value)
const noscriptMenu = '<noscript><iframe title="Site menu" src="/site-menu" class="h-64 w-full border-0"></iframe></noscript>'
useHead({ noscript: [{ innerHTML: '<style>[data-pending]{visibility:visible!important}</style>' }] })
</script>

<template>
  <header class="border-b border-edge bg-nav text-fg print:hidden">
    <div class="flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2">
      <a href="/" class="flex items-center gap-2 text-xl text-fg no-underline">
        <img src="/ietf-logo-nor.svg" alt="" class="h-auto w-15 dark:hidden" />
        <img src="/ietf-logo-nor-white.svg" alt="" class="hidden h-auto w-15 dark:block" />
        Datatracker
      </a>
      <MainNav :menu="menu" />
      <MobileNav :menu="menu" />
      <div class="ml-auto flex w-full flex-wrap items-center gap-2 sm:w-auto sm:flex-nowrap">
        <DocSearch />
        <div :data-pending="pending ? '' : undefined" :class="['flex items-center gap-2', pending ? 'invisible' : '']" :inert="pending || undefined">
          <a
            v-if="!mine?.authenticated"
            :href="signInHref"
            rel="nofollow"
            class="hidden rounded-md bg-accent px-3 py-1.5 text-accent-fg no-underline sm:block">
            Sign in
          </a>
          <UserMenu :node="userNode" :label="userLabel" :sign-out="mine?.sign_out" />
        </div>
      </div>
    </div>
    <!-- Vue cannot hydrate <noscript> children, so this is emitted as static HTML. -->
    <div v-html="noscriptMenu" />
  </header>
</template>

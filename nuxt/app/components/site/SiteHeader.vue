<script setup lang="ts">
import type { MenuNode } from '~/types/menu'

// The site header scrolls with the page: it is not fixed or sticky (a fixed header can obscure
// focused content, WCAG 2.4.11, and eats viewport height at high zoom).
const { data: site } = await useSite()
const { data: mine, loaded, load } = useMyHeader()
const route = useRoute()

onMounted(load)

const menu = computed<MenuNode[]>(() => mergeMenuItems(site.value?.menu ?? [], mine.value?.items ?? {}))
// A signed-in user gets a full replacement User menu (labelled with their username); an anonymous
// visitor gets the anonymous one from the site data.
const userNode = computed<MenuNode>(
  () => mine.value?.user_menu ?? mergeMenuItems(site.value ? [site.value.user_menu] : [], mine.value?.items ?? {})[0] ?? { label: 'User' }
)
const userLabel = computed(() => userNode.value.label)
const signInHref = computed(() => `/accounts/login/?next=${encodeURIComponent(route.fullPath)}`)

// Until the per-user data arrives the user-specific controls keep their space but are hidden, so
// nothing shifts and a signed-in user never sees a "Sign in" flash. Without JavaScript they stay
// visible (see the noscript style below).
const pending = computed(() => !loaded.value)
const noscriptMenu = '<noscript><iframe title="Site menu" src="/site-menu" class="h-64 w-full border-0"></iframe></noscript>'
useHead({ noscript: [{ innerHTML: '<style>[data-pending]{visibility:visible!important}</style>' }] })
</script>

<template>
  <header class="border-b border-edge bg-nav text-fg print:hidden">
    <div class="flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2">
      <a href="/" class="flex items-center gap-2 text-xl text-fg no-underline">
        <img src="/ietf-logo-nor.svg" alt="" class="h-auto w-[60px] dark:hidden" />
        <img src="/ietf-logo-nor-white.svg" alt="" class="hidden h-auto w-[60px] dark:block" />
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
    <!-- Vue cannot hydrate <noscript> children, so it is emitted as static HTML. -->
    <div v-html="noscriptMenu" />
  </header>
</template>

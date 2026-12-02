<template>
  <!-- Mirrors Bootstrap's navbar (flex, wrap, space-between) so the header has the same size and
       wrapping as the Django header at every width. -->
  <header class="bg-nav py-2 text-fg print:hidden">
    <div class="flex w-full flex-wrap items-center justify-between px-3 lg:flex-nowrap">
      <a :href="HOME_PATH" class="mr-4 shrink-0 py-1.25 text-xl leading-normal whitespace-nowrap text-fg no-underline">
        <img :src="IETF_LOGO_NOR_SRC" alt="" class="mr-2 inline h-auto w-15 align-middle dark:hidden" />
        <img :src="IETF_LOGO_NOR_WHITE_SRC" alt="" class="mr-2 hidden h-auto w-15 align-middle dark:inline" />
        Datatracker
      </a>
      <MainNav
        :menu="menu"
        :user="userNode"
        :label="userLabel"
        :sign-out="mine?.sign_out"
        :pending="pending" />
      <div class="flex items-center">
        <a :href="BUG_REPORT_URL" target="_blank" rel="noopener" class="mr-6 hidden text-danger no-underline xl:inline">
          Report a bug<span class="sr-only"> (opens in a new tab)</span> <BugIcon />
        </a>
        <a
          v-if="!mine?.authenticated"
          :href="signInHref"
          rel="nofollow"
          :data-pending="pending ? '' : undefined"
          :class="['mr-1 hidden rounded-md border border-transparent bg-accent px-3 py-1.5 text-center leading-normal text-accent-fg no-underline sm:block', pending ? 'invisible' : '']"
          :inert="pending || undefined">
          Sign in
        </a>
        <DocSearch />
      </div>
      <MobileNav :menu="menu" :user="userNode" :sign-out="mine?.sign_out" />
    </div>
    <!-- Vue cannot hydrate <noscript> children, so this is emitted as static HTML. -->
    <div v-html="noscriptMenu" />
  </header>
</template>

<script setup lang="ts">
import type { MenuNode } from '~/types/menu'
import { HOME_PATH, IETF_LOGO_NOR_SRC, IETF_LOGO_NOR_WHITE_SRC, BUG_REPORT_URL, loginUrl, SITE_MENU_PATH } from '~/utils/urls'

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
const signInHref = computed(() => loginUrl(route.fullPath))

// User-specific controls are hidden until per-user data loads. This prevents layout shift and a
// Sign in flash. The noscript style shows them without JavaScript.
const pending = computed(() => !loaded.value)
const noscriptMenu = `<noscript><iframe title="Site menu" src="${SITE_MENU_PATH}" class="h-64 w-full border-0"></iframe></noscript>`
useHead({ noscript: [{ innerHTML: '<style>[data-pending]{visibility:visible!important}</style>' }] })
</script>

<template>
  <!-- Mirrors Bootstrap's navbar (flex, wrap, space-between) so the header has the same size and
       wrapping as the Django header at every width. -->
  <header class="fixed inset-x-0 top-0 z-30 bg-bg-nav py-2 text-fg-default print:hidden">
    <div class="flex w-full flex-wrap items-center justify-between px-3 lg:flex-nowrap">
      <Anchor :href="HOME_PATH" class="mr-4 shrink-0 py-1.25 text-xl leading-normal whitespace-nowrap text-fg-default no-underline">
        <img :src="IETF_LOGO_NOR_PATH" alt="" class="mr-2 inline h-auto w-15 align-middle dark:hidden" />
        <img :src="IETF_LOGO_NOR_WHITE_PATH" alt="" class="mr-2 hidden h-auto w-15 align-middle dark:inline" />
        Datatracker
      </Anchor>
      <MainNav
        :menu="menu"
        :user="userNode"
        :label="userLabel"
        :sign-out-form="myHeader?.sign_out"
        :is-pending="isPending" />
      <div class="flex items-center">
        <Anchor :href="BUG_REPORT_URL" target="_blank" class="mr-6 hidden text-fg-danger no-underline xl:inline">
          Report a bug<span class="sr-only"> (opens in a new tab)</span> <BugIcon />
        </Anchor>
        <Anchor
          v-if="!myHeader?.is_authenticated"
          :href="signInRelativeUrl"
          rel="nofollow"
          :data-pending="isPending ? '' : undefined"
          :class="['mr-1 hidden rounded-md border border-transparent bg-bg-accent px-3 py-1.5 text-center leading-normal text-fg-accent no-underline sm:block', isPending ? 'invisible' : '']"
          :inert="isPending || undefined">
          Sign in
        </Anchor>
        <DocSearch />
      </div>
      <MobileNav :menu="menu" :user="userNode" :sign-out-form="myHeader?.sign_out" />
    </div>
  </header>
</template>

<script setup lang="ts">
import type { MenuNode } from '~/types/menu'
import { HOME_PATH, IETF_LOGO_NOR_PATH, IETF_LOGO_NOR_WHITE_PATH, BUG_REPORT_URL, buildLoginRelativeUrl } from '~/utils/urls'

// The header is fixed, as in Django, so it stays visible. The page offset and scroll padding in
// main.css keep content and focused elements from sitting under it (WCAG 2.4.11).
const { data: site } = await useSiteMenuAndFooter()
const { data: myHeader, isLoaded } = useSignedInHeader()
const route = useRoute()


const menu = computed<MenuNode[]>(() => mergeMenuItems(site.value?.menu ?? [], myHeader.value?.items ?? {}))
// Signed-in users get a full replacement User menu, labelled with the username. Anonymous
// visitors get the anonymous menu.
const userNode = computed<MenuNode>(() => {
  if (myHeader.value?.user_menu) {
    return myHeader.value.user_menu
  }
  if (!site.value) {
    return { label: 'User' }
  }
  const [anonymousMenu] = mergeMenuItems([site.value.user_menu], myHeader.value?.items ?? {})
  return anonymousMenu ?? { label: 'User' }
})
const userLabel = computed(() => userNode.value.label)
// The server-rendered route is safe to use here, because shared caches key responses by URL.
const signInRelativeUrl = computed(() => buildLoginRelativeUrl(route.fullPath))

// User-specific controls are hidden until per-user data loads. This prevents layout shift and
// briefly displaying the Sign in button to a signed-in user. The noscript style shows them without
// JavaScript.
const isPending = computed(() => !isLoaded.value)
// The explicit priority fixes this tag's place in the head. Without it, its order against tags that
// pages register after an await depends on timing, and concurrent renders differ.
const noscriptShowPendingStyleHtml = '<style>[data-pending]{visibility:visible!important}</style>'
useHead({ noscript: [{ innerHTML: noscriptShowPendingStyleHtml, tagPriority: 'low' }] })
</script>

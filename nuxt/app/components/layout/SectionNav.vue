<template>
  <nav aria-label="On this page" class="lg:sticky lg:top-(--header-offset) lg:self-start lg:pt-3">
    <button
      type="button"
      class="flex w-full items-center justify-between rounded-md border border-edge-strong bg-bg-body px-3 py-1.5 text-left font-bold lg:hidden"
      :aria-expanded="isOpen"
      aria-controls="section-nav-list"
      @click="isOpen = !isOpen"
    >
      On this page
      <span aria-hidden="true">{{ isOpen ? '−' : '+' }}</span>
    </button>
    <h2 class="mb-2 hidden text-sm font-bold text-fg-muted uppercase lg:block">On this page</h2>
    <ul id="section-nav-list" :class="[isOpen ? 'mt-2' : 'hidden', 'm-0 list-none border-l-2 border-edge-default p-0 lg:mt-0 lg:block']">
      <li v-for="section in sections" :key="section.id">
        <a
          :href="`#${section.id}`"
          :aria-current="section.id === currentSectionId ? 'location' : undefined"
          :class="[linkClass, section.id === currentSectionId ? 'border-bg-primary font-bold' : 'border-transparent']"
          @click="chooseSection(section.id)"
        >
          {{ section.title }}
        </a>
        <ul v-if="section.children?.length" class="m-0 list-none p-0">
          <li v-for="child in section.children" :key="child.id">
            <a
              :href="`#${child.id}`"
              :aria-current="child.id === currentSectionId ? 'location' : undefined"
              :class="[linkClass, 'pl-6 text-sm', child.id === currentSectionId ? 'border-bg-primary font-bold' : 'border-transparent']"
              @click="chooseSection(child.id)"
            >
              {{ child.title }}
            </a>
          </li>
        </ul>
      </li>
    </ul>
  </nav>
</template>

<script setup lang="ts">
import { useEventListener } from '@vueuse/core'
import { invariant } from 'es-toolkit'
// A section MAY list subsections, one level deep, for a PageSection nested in another.
export type SectionLink = { id: string; title: string; children?: SectionLink[] }

// The "On this page" list. The current section is marked for assistive technology with
// aria-current and is not announced when it changes while scrolling.
type Props = { sections: SectionLink[] }
const props = defineProps<Props>()

const linkClass = '-ml-0.5 block border-l-2 py-1 pl-3 text-fg-link no-underline hover:underline'
const isOpen = ref(false)
// Parents and subsections in page order.
const flat = computed(() => props.sections.flatMap((section) => [section, ...(section.children ?? [])]))
const currentSectionId = ref(props.sections[0]?.id)

// A section is current once its heading is in the top 40% of the viewport. At the end of the page
// the last section is current, because a short last section cannot scroll that far.
const CURRENT_REGION_HEIGHT_FRACTION = 0.4
// Fractional scroll positions can stop short of the bottom by a pixel or so.
const PAGE_END_TOLERANCE_PX = 2
// After a choice, the chosen entry stays current until the person scrolls.
let isCurrentSectionLocked = false
let animationFrameId = 0

const chooseSection = (id: string) => {
  currentSectionId.value = id
  isOpen.value = false
  isCurrentSectionLocked = true
}

const unlockCurrentSection = () => {
  isCurrentSectionLocked = false
}

const updateCurrentSection = () => {
  animationFrameId = 0
  if (isCurrentSectionLocked) {
    return
  }
  const last = flat.value[flat.value.length - 1]
  if (last && window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - PAGE_END_TOLERANCE_PX) {
    currentSectionId.value = last.id
    return
  }
  const currentRegionBottomPx = window.innerHeight * CURRENT_REGION_HEIGHT_FRACTION
  let found = flat.value[0]
  for (const section of flat.value) {
    const sectionElement = document.getElementById(section.id)
    invariant(sectionElement, `The section navigation lists #${section.id}, which is not on the page`)
    if (sectionElement.getBoundingClientRect().top > currentRegionBottomPx) {
      continue
    }
    found = section
  }
  currentSectionId.value = found?.id
}

const scheduleCurrentSectionUpdate = () => {
  if (animationFrameId) {
    return
  }
  animationFrameId = requestAnimationFrame(updateCurrentSection)
}

const userEvents = ['wheel', 'touchmove', 'keydown'] as const

// The listeners are removed when the component unmounts.
useEventListener('scroll', scheduleCurrentSectionUpdate, { passive: true })
for (const name of userEvents) {
  useEventListener(name, unlockCurrentSection, { passive: true })
}

onMounted(updateCurrentSection)
onBeforeUnmount(() => cancelAnimationFrame(animationFrameId))
</script>

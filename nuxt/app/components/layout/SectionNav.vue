<template>
  <nav aria-label="On this page" class="lg:sticky lg:top-(--header-offset) lg:self-start lg:pt-3">
    <button
      type="button"
      class="flex w-full items-center justify-between rounded-md border border-edge-strong bg-surface px-3 py-1.5 text-left font-bold lg:hidden"
      :aria-expanded="open"
      aria-controls="section-nav-list"
      @click="open = !open"
    >
      On this page
      <span aria-hidden="true">{{ open ? '−' : '+' }}</span>
    </button>
    <h2 class="mb-2 hidden text-sm font-bold text-fg-muted uppercase lg:block">On this page</h2>
    <ul id="section-nav-list" :class="[open ? 'mt-2' : 'hidden', 'm-0 list-none border-l-2 border-edge p-0 lg:mt-0 lg:block']">
      <li v-for="section in sections" :key="section.id">
        <a
          :href="`#${section.id}`"
          :aria-current="section.id === current ? 'location' : undefined"
          :class="[linkClass, section.id === current ? 'border-primary font-bold' : 'border-transparent']"
          @click="choose(section.id)"
        >
          {{ section.title }}
        </a>
        <ul v-if="section.children?.length" class="m-0 list-none p-0">
          <li v-for="child in section.children" :key="child.id">
            <a
              :href="`#${child.id}`"
              :aria-current="child.id === current ? 'location' : undefined"
              :class="[linkClass, 'pl-6 text-sm', child.id === current ? 'border-primary font-bold' : 'border-transparent']"
              @click="choose(child.id)"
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
// A section MAY list subsections, one level deep, for a PageSection nested in another.
export type SectionLink = { id: string; title: string; children?: SectionLink[] }

// The "On this page" list. The current section is marked for assistive technology with
// aria-current and is not announced when it changes while scrolling.
const props = defineProps<{ sections: SectionLink[] }>()

const linkClass = '-ml-0.5 block border-l-2 py-1 pl-3 text-link no-underline hover:underline'
const open = ref(false)
// Parents and subsections in page order.
const flat = computed(() => props.sections.flatMap((section) => [section, ...(section.children ?? [])]))
const current = ref(props.sections[0]?.id)

// A section is current once its heading is in the top 40% of the viewport. At the end of the page
// the last section is current, because a short last section cannot scroll that far.
const CURRENT_REGION = 0.4
// After a choice, the chosen entry stays current until the person scrolls.
let locked = false
let frame = 0

const choose = (id: string) => {
  current.value = id
  open.value = false
  locked = true
}

const unlock = () => {
  locked = false
}

const update = () => {
  frame = 0
  if (locked) {
    return
  }
  const last = flat.value[flat.value.length - 1]
  if (last && window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) {
    current.value = last.id
    return
  }
  const limit = window.innerHeight * CURRENT_REGION
  let found = flat.value[0]
  for (const section of flat.value) {
    const top = document.getElementById(section.id)?.getBoundingClientRect().top
    if (top !== undefined && top <= limit) {
      found = section
    }
  }
  current.value = found?.id
}

const schedule = () => {
  if (!frame) {
    frame = requestAnimationFrame(update)
  }
}

const userEvents = ['wheel', 'touchmove', 'keydown'] as const

onMounted(() => {
  window.addEventListener('scroll', schedule, { passive: true })
  for (const name of userEvents) {
    window.addEventListener(name, unlock, { passive: true })
  }
  update()
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', schedule)
  for (const name of userEvents) {
    window.removeEventListener(name, unlock)
  }
  cancelAnimationFrame(frame)
})
</script>

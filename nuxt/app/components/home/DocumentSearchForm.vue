<template>
  <form method="get" :action="DOC_SEARCH_PATH" role="search" :aria-labelledby="headingId" @reset="by = DEFAULT_BY">
    <h2 :id="headingId" class="mb-4 text-3xl">IETF Document Search</h2>

    <label for="doc-name" class="mb-1 block font-bold">Document name, title or RFC number</label>
    <div class="flex gap-2">
      <input id="doc-name" name="name" type="text" autocomplete="off" :class="field" />
      <button type="submit" :class="[button, 'border-primary bg-primary text-primary-fg']">Search</button>
    </div>

    <details class="mt-4 rounded-md border border-edge">
      <summary class="flex cursor-pointer list-none items-center justify-between px-5 py-3 font-bold">
        Additional search criteria
        <svg class="size-4 transition-transform in-open:rotate-180" viewBox="0 0 12 12" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4l4 4 4-4" /></svg>
      </summary>

      <div class="grid gap-6 p-5">
        <fieldset class="grid gap-2 sm:grid-cols-3">
          <legend class="mb-2 font-bold sm:float-left sm:mb-0">Document type</legend>
          <div class="grid gap-1 sm:col-span-2 sm:col-start-2">
            <label class="flex items-center gap-2"><input type="checkbox" name="rfcs" checked class="size-4" /> RFC</label>
            <label class="flex items-center gap-2"><input type="checkbox" name="activedrafts" checked class="size-4" /> Internet-Draft (active)</label>
            <label class="flex items-center gap-2"><input type="checkbox" name="olddrafts" class="size-4" /> Internet-Draft (expired, replaced or withdrawn)</label>
            <label v-for="type in options.document_types" :key="type.value" class="flex items-center gap-2">
              <input type="checkbox" name="doctypes" :value="type.value" class="size-4" /> {{ type.label }}
            </label>
          </div>
        </fieldset>

        <fieldset class="grid gap-4">
          <legend class="mb-2 font-bold">Search by</legend>

          <SearchByRow v-slot="{ labelledBy, select }" v-model="by" value="author" label="Author or affiliation name">
            <input type="text" name="author" :aria-labelledby="labelledBy" :class="field" @input="select" />
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, select }" v-model="by" value="group" label="WG">
            <input type="text" name="group" :aria-labelledby="labelledBy" :class="field" @input="select" />
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, select }" v-model="by" value="area" label="Area">
            <select name="area" :aria-labelledby="labelledBy" :class="field" @change="select">
              <option value="">any area</option>
              <option v-for="area in options.areas" :key="area.value" :value="area.value">{{ area.label }}</option>
            </select>
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, select }" v-model="by" value="ad" label="AD">
            <select name="ad" :aria-labelledby="labelledBy" :class="field" @change="select">
              <option value="">any AD</option>
              <optgroup v-for="group in options.area_directors" :key="group.label" :label="group.label">
                <option v-for="ad in group.options" :key="ad.value" :value="ad.value">{{ ad.label }}</option>
              </optgroup>
            </select>
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, select }" v-model="by" value="state" label="IESG state">
            <select name="state" :aria-labelledby="labelledBy" :class="field" @change="select">
              <option value="">any state</option>
              <option v-for="state in options.iesg_states" :key="state.value" :value="state.value">{{ state.label }}</option>
            </select>
            <select name="substate" aria-label="IESG substate" :class="field" @change="select">
              <option value="">any substate</option>
              <option v-for="substate in options.iesg_substates" :key="substate.value" :value="substate.value">{{ substate.label }}</option>
            </select>
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, select }" v-model="by" value="irtfstate" label="IRTF state">
            <select name="irtfstate" :aria-labelledby="labelledBy" :class="field" @change="select">
              <option value="">any state</option>
              <option v-for="state in options.irtf_states" :key="state.value" :value="state.value">{{ state.label }}</option>
            </select>
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, select }" v-model="by" value="stream" label="Stream">
            <select name="stream" :aria-labelledby="labelledBy" :class="field" @change="select">
              <option value="">any stream</option>
              <option v-for="stream in options.streams" :key="stream.value" :value="stream.value">{{ stream.label }}</option>
            </select>
          </SearchByRow>
        </fieldset>

        <div class="flex gap-2">
          <button type="submit" :class="[button, 'border-primary bg-primary text-primary-fg']">Search</button>
          <button type="reset" :class="[button, 'border-edge-strong bg-surface text-fg']">Clear</button>
        </div>
      </div>
    </details>

    <p class="mt-12 mb-0 flex flex-wrap justify-center gap-2">
      <Anchor :href="IETF_SEARCH_URL" :class="[button, 'border-link no-underline']">Search page for www.ietf.org website</Anchor>
      <Anchor :href="MAIL_ARCHIVE_URL" :class="[button, 'border-link no-underline']">Search page for IETF mail list archives</Anchor>
    </p>
  </form>
</template>

<script setup lang="ts">
import type { HomeResponse } from '~/types/api'
import { DOC_SEARCH_PATH, IETF_SEARCH_URL, MAIL_ARCHIVE_URL } from '~/utils/urls'

// A plain GET form to the Django document search page that works without JavaScript. The server ignores the fields
// of any "search by" choice other than the selected one. With JavaScript, editing a field also
// selects its radio button.
defineProps<{ options: HomeResponse }>()

const DEFAULT_BY = 'group'
const by = ref(DEFAULT_BY)
const field = 'block w-full rounded-md border border-edge-strong bg-surface px-3 py-1.5 leading-normal text-fg'
const button = 'rounded-md border px-3 py-1.5 leading-normal'
const headingId = useId()
</script>

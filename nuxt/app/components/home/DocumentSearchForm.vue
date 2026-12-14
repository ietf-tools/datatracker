<template>
  <form method="get" :action="DOC_SEARCH_PATH" role="search" :aria-labelledby="headingId" @reset="searchBy = DEFAULT_SEARCH_BY">
    <h2 :id="headingId" class="mb-4 text-3xl">IETF Document Search</h2>

    <label for="doc-name" class="mb-1 block font-bold">Document name, title or RFC number</label>
    <div class="flex gap-2">
      <input id="doc-name" name="name" type="text" autocomplete="off" :class="fieldClass" />
      <button type="submit" :class="[buttonClass, 'border-bg-primary bg-bg-primary text-fg-primary']">Search</button>
    </div>

    <details class="mt-4 rounded-md border border-edge-default">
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

          <SearchByRow v-slot="{ labelledBy, selectSearchByOption }" v-model="searchBy" value="author" label="Author or affiliation name">
            <input type="text" name="author" :aria-labelledby="labelledBy" :class="fieldClass" @input="selectSearchByOption" />
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, selectSearchByOption }" v-model="searchBy" value="group" label="WG">
            <input type="text" name="group" :aria-labelledby="labelledBy" :class="fieldClass" @input="selectSearchByOption" />
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, selectSearchByOption }" v-model="searchBy" value="area" label="Area">
            <select name="area" :aria-labelledby="labelledBy" :class="fieldClass" @change="selectSearchByOption">
              <option value="">any area</option>
              <option v-for="area in options.areas" :key="area.value" :value="area.value">{{ area.label }}</option>
            </select>
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, selectSearchByOption }" v-model="searchBy" value="ad" label="AD">
            <select name="ad" :aria-labelledby="labelledBy" :class="fieldClass" @change="selectSearchByOption">
              <option value="">any AD</option>
              <optgroup v-for="group in options.area_directors" :key="group.label" :label="group.label">
                <option v-for="ad in group.options" :key="ad.value" :value="ad.value">{{ ad.label }}</option>
              </optgroup>
            </select>
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, selectSearchByOption }" v-model="searchBy" value="state" label="IESG state">
            <select name="state" :aria-labelledby="labelledBy" :class="fieldClass" @change="selectSearchByOption">
              <option value="">any state</option>
              <option v-for="state in options.iesg_states" :key="state.value" :value="state.value">{{ state.label }}</option>
            </select>
            <select name="substate" aria-label="IESG substate" :class="fieldClass" @change="selectSearchByOption">
              <option value="">any substate</option>
              <option v-for="substate in options.iesg_substates" :key="substate.value" :value="substate.value">{{ substate.label }}</option>
            </select>
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, selectSearchByOption }" v-model="searchBy" value="irtfstate" label="IRTF state">
            <select name="irtfstate" :aria-labelledby="labelledBy" :class="fieldClass" @change="selectSearchByOption">
              <option value="">any state</option>
              <option v-for="state in options.irtf_states" :key="state.value" :value="state.value">{{ state.label }}</option>
            </select>
          </SearchByRow>

          <SearchByRow v-slot="{ labelledBy, selectSearchByOption }" v-model="searchBy" value="stream" label="Stream">
            <select name="stream" :aria-labelledby="labelledBy" :class="fieldClass" @change="selectSearchByOption">
              <option value="">any stream</option>
              <option v-for="stream in options.streams" :key="stream.value" :value="stream.value">{{ stream.label }}</option>
            </select>
          </SearchByRow>
        </fieldset>

        <div class="flex gap-2">
          <button type="submit" :class="[buttonClass, 'border-bg-primary bg-bg-primary text-fg-primary']">Search</button>
          <button type="reset" :class="[buttonClass, 'border-edge-strong bg-bg-body text-fg-default']">Clear</button>
        </div>
      </div>
    </details>

    <p class="mt-12 mb-0 flex flex-wrap justify-center gap-2">
      <Anchor :href="IETF_SEARCH_URL" :class="[buttonClass, 'border-fg-link no-underline']">Search page for www.ietf.org website</Anchor>
      <Anchor :href="MAIL_ARCHIVE_URL" :class="[buttonClass, 'border-fg-link no-underline']">Search page for IETF mail list archives</Anchor>
    </p>
  </form>
</template>

<script setup lang="ts">
import type { HomeResponse } from '~/types/api'
import type { SearchBy } from './searchBy'
import { DOC_SEARCH_PATH, IETF_SEARCH_URL, MAIL_ARCHIVE_URL } from '~/utils/urls'

// A plain GET form to the Django document search page that works without JavaScript. The server ignores the fields
// of any "search by" choice other than the selected one. With JavaScript, editing a field also
// selects its radio button.
type Props = { options: HomeResponse }
defineProps<Props>()

const DEFAULT_SEARCH_BY: SearchBy = 'group'
const searchBy = ref<SearchBy>(DEFAULT_SEARCH_BY)
const fieldClass = 'block w-full rounded-md border border-edge-strong bg-bg-body px-3 py-1.5 leading-normal text-fg-default'
const buttonClass = 'rounded-md border px-3 py-1.5 leading-normal'
const headingId = useId()
</script>

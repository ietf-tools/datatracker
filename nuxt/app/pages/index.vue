<script setup lang="ts">
import { AccordionRoot, AccordionItem, AccordionHeader, AccordionTrigger, AccordionContent } from 'reka-ui'

useHead({ title: 'Datatracker' })
</script>

<template>
  <div>
    <h1 class="mb-4 text-2xl font-semibold">Home</h1>
    <p class="mb-4">Placeholder page rendered with the default layout.</p>
    <AccordionRoot type="single" collapsible class="rounded border border-slate-200">
      <AccordionItem value="reka">
        <AccordionHeader>
          <AccordionTrigger class="w-full px-3 py-2 text-left">Reka UI works</AccordionTrigger>
        </AccordionHeader>
        <AccordionContent class="px-3 pb-3">Headless primitive, styled with Tailwind.</AccordionContent>
      </AccordionItem>
    </AccordionRoot>
  </div>
</template>

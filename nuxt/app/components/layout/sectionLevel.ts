import type { InjectionKey } from 'vue'

/** The levels of the HTML headings h1 to h6. */
export type HeadingLevel = 1 | 2 | 3 | 4 | 5 | 6

/** The heading levels of a PageSection. The h1 is the page title in PageHeader, and the section navigation lists one level of subsections. */
export type SectionLevel = 2 | 3

/** The heading level of the enclosing PageSection. */
export const SECTION_LEVEL: InjectionKey<SectionLevel> = Symbol('section-level')

/** A form's error summary is one level below its section. */
export const SUMMARY_LEVEL_BY_SECTION_LEVEL: Record<SectionLevel, HeadingLevel> = { 2: 3, 3: 4 }

import type { InjectionKey } from 'vue'

/** The heading level of the enclosing PageSection. A form's error summary is one level below it. */
export const SECTION_LEVEL: InjectionKey<number> = Symbol('section-level')

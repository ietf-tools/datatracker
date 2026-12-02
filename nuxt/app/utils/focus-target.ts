// Moving focus to an element that is not normally focusable (the skip link target).
// `tabindex="-1"` is present only while the element holds focus, so a later click does not
// leave keyboard scrolling anchored on it. (Pattern borrowed from the RFC Editor site.)
export const focusTemporarily = (element: HTMLElement): void => {
  if (!element.hasAttribute('tabindex')) {
    element.setAttribute('tabindex', '-1')
    element.addEventListener('blur', () => element.removeAttribute('tabindex'), { once: true })
  }
  element.focus()
}

/** Focuses the page's main heading, else `<main>` itself. */
export const focusMain = (): boolean => {
  const target = document.querySelector<HTMLElement>('main h1') ?? document.querySelector<HTMLElement>('main')
  if (!target) {
    return false
  }
  focusTemporarily(target)
  return true
}

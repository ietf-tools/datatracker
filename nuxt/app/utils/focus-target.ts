// Focuses targets that are not normally focusable, such as the skip link target.
// tabindex="-1" is set only while the element has focus, so later clicks do not anchor keyboard
// scrolling to it.
export const focusTemporarily = (element: HTMLElement): void => {
  if (!element.hasAttribute('tabindex')) {
    element.setAttribute('tabindex', '-1')
    element.addEventListener('blur', () => element.removeAttribute('tabindex'), { once: true })
  }
  element.focus()
}

/** Focuses the main heading, or `<main>` if there is none. */
export const focusMain = (): boolean => {
  const heading = document.querySelector('main h1')
  const target = heading instanceof HTMLElement ? heading : document.querySelector('main')
  if (!target) {
    return false
  }
  focusTemporarily(target)
  return true
}

/** Logs a failed load, including one that failed during server rendering. A failure does not stop the page. */
export const logFailure = (error: Ref<Error | undefined | null>, message: string) =>
  watch(
    error,
    (failure) => {
      if (!failure) {
        return
      }
      console.error(message, failure)
    },
    { immediate: true }
  )

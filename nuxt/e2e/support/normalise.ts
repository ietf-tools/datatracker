const UUID_PATTERN = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g

/** Replaces generated ids (UUIDs) so renders of the same page can be compared. */
export const normaliseIds = (html: string): string => html.replace(UUID_PATTERN, '<id>')

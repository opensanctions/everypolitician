// The admin's screens by path. Lists keep their view in the query string (see
// view.ts); a resource's page is its id under the list's path.

export const BODIES_PATH = '/admin/bodies/';
export const PERSONS_PATH = '/admin/people/';
export const POSITIONS_PATH = '/admin/positions/';
export const TERRITORIES_PATH = '/admin/territories/';

/** Return the URL of a body's page. */
export function bodyHref(id: number): string {
  return `${BODIES_PATH}${id}/`;
}

/** Return the URL of a person's page. */
export function personHref(id: number): string {
  return `${PERSONS_PATH}${id}/`;
}

/** Return the URL of a position's page. */
export function positionHref(id: number): string {
  return `${POSITIONS_PATH}${id}/`;
}

/** Return the URL of a territory's page. */
export function territoryHref(id: number): string {
  return `${TERRITORIES_PATH}${id}/`;
}

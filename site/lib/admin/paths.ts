// The admin's screens by path. Lists keep their view in the query string (see
// view.ts); a resource's page is its id under the list's path.

export const POSITIONS_PATH = '/admin/positions/';
export const TERRITORIES_PATH = '/admin/territories/';

/** Return the URL of a position's page. */
export function positionHref(id: number): string {
  return `${POSITIONS_PATH}${id}/`;
}

/** Return the URL of a territory's page. */
export function territoryHref(id: number): string {
  return `${TERRITORIES_PATH}${id}/`;
}

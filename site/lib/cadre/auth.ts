import 'server-only';

import { headers } from 'next/headers';

import { CadreError } from '@/lib/cadre/errors';

const IAP_HEADER = 'x-goog-iap-jwt-assertion';

/**
 * Return the headers that make a cadre call as the admin user behind this request.
 *
 * Every admin read and write goes through it, so cadre authorizes and audits the person,
 * not the site. IAP signs the user in and the site forwards its assertion as
 * `Authorization: IAP …`, since the load balancer strips `x-goog-*` headers on the way
 * to cadre. Local development has no IAP, so there `CADRE_DEV_SECRET`, the user's
 * personal cadre secret, stands in for it. It never falls back to the site's own job token, which would make
 * the site the author of an admin's writes.
 */
export async function userCredential(): Promise<Record<string, string>> {
  const assertion = (await headers()).get(IAP_HEADER);
  if (assertion) {
    return { Authorization: `IAP ${assertion}` };
  }
  const devSecret = process.env.CADRE_DEV_SECRET;
  if (process.env.NODE_ENV === 'development' && devSecret) {
    return { Authorization: `Bearer ${devSecret}` };
  }
  throw new CadreError(
    401,
    'No IAP assertion on this request, and no CADRE_DEV_SECRET in development',
  );
}

/**
 * Return the headers that make a cadre call as the site itself.
 *
 * Only for reads that are the same for every account, which the site keeps across
 * requests: a person's own credential would key the cache to them. Never for a
 * write, which would make the site its author. `CADRE_SITE_SECRET` is a job
 * account's secret with data-viewer; in development the personal
 * `CADRE_DEV_SECRET` stands in for it.
 */
export function siteCredential(): Record<string, string> {
  const secret =
    process.env.CADRE_SITE_SECRET ||
    (process.env.NODE_ENV === 'development'
      ? process.env.CADRE_DEV_SECRET
      : undefined);
  if (!secret) {
    throw new CadreError(401, 'No CADRE_SITE_SECRET for the shared reads');
  }
  return { Authorization: `Bearer ${secret}` };
}

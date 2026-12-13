import type { Level, RecordRef, Status } from '@/lib/cadre/types';

/** rigour's levels of government plus `submunicipal`, from the widest down. */
export const LEVELS: readonly Level[] = [
  'international',
  'supranational',
  'national',
  'regional',
  'subregional',
  'municipal',
  'submunicipal',
];

/** cadre's statuses for territories and the other resources, the living one first. */
export const TERRITORY_STATUSES: readonly Status[] = [
  'active',
  'dissolved',
  'historical',
];

/** Show a rule's period in days as a reader says it: none, no end, years or months. */
export function formatSpan(days: number | null): string {
  if (days === null) return 'no end';
  if (days === 0) return 'none';
  const years = days / 365.25;
  if (days >= 360 && Math.abs(years - Math.round(years)) < 0.05) {
    const n = Math.round(years);
    return `${n} ${n === 1 ? 'year' : 'years'}`;
  }
  const months = Math.max(1, Math.round(days / 30.44));
  return `${months} ${months === 1 ? 'month' : 'months'}`;
}

/** Show a rule's levels from the top down, or "all levels" when it names every one. */
export function formatLevels(levels: Level[]): string {
  if (LEVELS.every((level) => levels.includes(level))) return 'all levels';
  return LEVELS.filter((level) => levels.includes(level)).join(', ');
}

/**
 * Map each rule that quotes the same text as an earlier rule to that rule's code.
 *
 * Regimes often split one clause into several rules; the page shows the quote once.
 */
export function sameTextAs(
  rules: { code: string; quote: string | null }[],
): Map<string, string> {
  const first = new Map<string, string>();
  const same = new Map<string, string>();
  for (const { code, quote } of rules) {
    if (!quote) continue;
    const earlier = first.get(quote);
    if (earlier) same.set(code, earlier);
    else first.set(quote, code);
  }
  return same;
}

/** Show a cadre timestamp's day, in UTC. */
export function formatDay(iso: string): string {
  return new Date(iso).toISOString().slice(0, 10);
}

/** Show a cadre timestamp to the minute, in UTC. */
export function formatStamp(iso: string): string {
  return new Date(iso).toISOString().slice(0, 16).replace('T', ' ');
}

/** Show a URL without its scheme or `www.`, which say nothing a reader needs. */
export function formatUrl(url: string): string {
  return url.replace(/^https?:\/\/(www\.)?/, '');
}

/** Name the site a source URL is on, without its scheme or `www.`. */
export function formatHost(url: string): string {
  try {
    return new URL(url).host.replace(/^www\./, '');
  } catch {
    return url;
  }
}

/** Show a count or amount the one way the admin writes numbers, with thousands grouped. */
export function formatNumber(n: number): string {
  return n.toLocaleString('en');
}

/** Count things in words, such as `1 fact` or `3 facts`, for a button or summary. */
export function formatCount(n: number, noun: string): string {
  return `${formatNumber(n)} ${noun}${n === 1 ? '' : 's'}`;
}

/** Name a resource by cadre's own record of it, `ep/12`, as headers and dialogs do. */
export function formatRef(id: number): string {
  return `ep/${id}`;
}

/** Write a record as `namespace/key`, the form a select offers it in. */
export function formatRecord({ namespace, key }: RecordRef): string {
  return `${namespace}/${key}`;
}

/** Read a record back from `namespace/key`; a key may itself hold slashes. */
export function parseRecord(text: string): RecordRef {
  const [namespace, ...key] = text.split('/');
  return { namespace, key: key.join('/') };
}

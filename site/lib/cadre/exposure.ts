import 'server-only';

import { cache } from 'react';

import { cadreFetch } from '@/lib/cadre/client';
import { formatAfterOffice, formatSpan } from '@/lib/cadre/format';
import type {
  PersonExposure,
  PositionExposure,
  RuleRead,
  RuleWindow,
  TenureExposure,
  TenureRead,
  WindowState,
} from '@/lib/cadre/types';

/** Return what the regimes say about a position; the layout's counter and the tab share it. */
export const getPositionExposure = cache(
  (id: number): Promise<PositionExposure> =>
    cadreFetch<PositionExposure>(`/positions/${id}/exposure`),
);

/** Return what the regimes say about a person today; the layout's counter and the tab share it. */
export const getPersonExposure = cache((id: number): Promise<PersonExposure> =>
  cadreFetch<PersonExposure>(`/persons/${id}/exposure`),
);

const RANK: Record<WindowState, number> = {
  lapsed: 0,
  retained: 1,
  exposed: 2,
};

const NONE = '—';

/** Until when a regime requires treatment, then until when it still permits it. */
export type Phases = { exposed: string; retained: string };

// The later of two last days, or of two periods; null is no end and outlasts any.
function later<T extends string | number>(a: T | null, b: T | null): T | null {
  return a === null || b === null ? null : a > b ? a : b;
}

function latest<T extends string | number>(values: (T | null)[]): T | null {
  return values.reduce<T | null>((a, b) => later(a, b), values[0] ?? null);
}

// Retained reads as a dash when the regime permits nothing past what it requires.
function phases<T extends string | number>(
  exposed: T | null,
  retained: T | null,
  show: (value: T | null) => string,
): Phases {
  if (exposed === null) return { exposed: show(null), retained: NONE };
  if (retained !== null && retained <= exposed) {
    return { exposed: show(exposed), retained: NONE };
  }
  return { exposed: show(exposed), retained: show(retained) };
}

const showDay = (day: string | null) => day ?? 'no time limit';

/** Show a rule's two phases as periods after leaving office. */
export function rulePhases(rule: RuleRead): Phases {
  return phases(
    rule.after_office_minimum,
    rule.max_retention,
    formatAfterOffice,
  );
}

/**
 * Show a tenure's two phases under one regime, folded over the regime's rules.
 *
 * An ended tenure has dates; a tenure still held has only the periods after leaving
 * office, read from the rules its windows name.
 */
export function tenurePhases(
  windows: RuleWindow[],
  open: boolean,
  rules: Map<string, RuleRead>,
): Phases {
  if (!open) {
    return phases(
      latest(windows.map((w) => w.exposed_until)),
      latest(windows.map((w) => w.retained_until)),
      showDay,
    );
  }
  const covering = windows.flatMap((w) => rules.get(w.rule) ?? []);
  return phases(
    latest(covering.map((r) => r.after_office_minimum)),
    latest(covering.map((r) => r.max_retention)),
    formatAfterOffice,
  );
}

/** One row of a person's exposure: a position under a regime, or the positions it no longer covers. */
export type PersonExposureRow = {
  regime: string;
  /** The regime's first row, which names it. */
  first: boolean;
} & (
  | {
      kind: 'held';
      position: number;
      /** The person's tenures of the position, as the tenures list reads them. */
      tenures: TenureRead[];
      /** The state of the position's strongest tenure under the regime. */
      state: Exclude<WindowState, 'lapsed'>;
      phases: Phases;
      /** The phases repeat the row above, so they read as a ditto. */
      repeated: boolean;
    }
  | { kind: 'lapsed'; positions: number[] }
);

function strongest(windows: RuleWindow[]): WindowState {
  return windows.reduce<WindowState>(
    (s, w) => (RANK[w.state] > RANK[s] ? w.state : s),
    'lapsed',
  );
}

/**
 * Fold a person's tenure windows into one row per regime and position.
 *
 * Each regime is judged on its own: a position takes the state of its strongest
 * tenure under that regime, and the phases of that tenure. The positions a regime
 * no longer covers fold into one row at the end of its group. Positions sort by
 * `label`.
 */
export function personExposureRows(
  exposure: PersonExposure,
  tenures: TenureRead[],
  rules: Map<string, RuleRead>,
  label: (position: number) => string,
): PersonExposureRow[] {
  const read = new Map(tenures.map((t) => [t.id, t]));
  const regimes = [
    ...new Set(exposure.tenures.flatMap((t) => t.windows.map((w) => w.regime))),
  ].sort();
  const rows: PersonExposureRow[] = [];
  for (const regime of regimes) {
    const byPosition = new Map<number, TenureExposure[]>();
    for (const t of exposure.tenures) {
      if (!t.windows.some((w) => w.regime === regime)) continue;
      const held = byPosition.get(t.position.position) ?? [];
      byPosition.set(t.position.position, [...held, t]);
    }
    const positions = [...byPosition.keys()].sort((a, b) =>
      label(a).localeCompare(label(b)),
    );
    const lapsed: number[] = [];
    let previous: string | null = null;
    const start = rows.length;
    for (const position of positions) {
      const held = byPosition.get(position) ?? [];
      const ranked = held.map((t) => {
        const windows = t.windows.filter((w) => w.regime === regime);
        return { t, windows, state: strongest(windows) };
      });
      const best = ranked.reduce((b, r) =>
        RANK[r.state] > RANK[b.state] ? r : b,
      );
      if (best.state === 'lapsed') {
        lapsed.push(position);
        continue;
      }
      const shown = tenurePhases(best.windows, best.t.ended_on === null, rules);
      const key = `${shown.exposed}|${shown.retained}`;
      rows.push({
        regime,
        first: rows.length === start,
        kind: 'held',
        position,
        tenures: held.flatMap((t) => read.get(t.tenure) ?? []),
        state: best.state,
        phases: shown,
        repeated: key === previous,
      });
      previous = key;
    }
    if (lapsed.length > 0) {
      rows.push({
        regime,
        first: rows.length === start,
        kind: 'lapsed',
        positions: lapsed,
      });
    }
  }
  return rows;
}

/**
 * Say how long a person's data is kept, and by which rule, as the tab's last line.
 *
 * Returns the period and the rule that names it; the rule is absent when nothing
 * keeps the person, or the system rules cut the period short.
 */
export function formatKept(exposure: PersonExposure): {
  kept: string;
  rule?: string;
} {
  const kept = exposure.tenures.flatMap((t) =>
    t.retention ? [{ ...t.retention, period: t.position.retention }] : [],
  );
  if (kept.length === 0) return { kept: 'not kept: no rule names a period' };
  const longest = kept.reduce((a, b) =>
    later(a.until, b.until) === a.until ? a : b,
  );
  const until = exposure.retained_until;
  if (until === null) {
    const days = longest.period?.days ?? null;
    return {
      kept: `while a tenure is held, then ${formatSpan(days)}`,
      rule: longest.rule,
    };
  }
  const text = `until ${until}${exposure.retained ? '' : ', passed'}`;
  const cut = longest.until === null || longest.until > until;
  return cut
    ? { kept: `${text}, by the system rules` }
    : { kept: text, rule: longest.rule };
}

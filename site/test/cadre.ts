/**
 * Test fixtures - cadre's responses for behaviour tests.
 * These mock data at the system boundary (fetch, server actions).
 */
import type {
  Account,
  FactRead,
  FactsRead,
  Regime,
  RuleLink,
  RuleRead,
} from '@/lib/cadre/types';

const T = '2026-12-07T10:00:00Z';

function account(
  id: number,
  kind: Account['kind'],
  name: string,
  roles: string[],
  extra: Partial<Account> = {},
): Account {
  return {
    id,
    kind,
    name,
    email: kind === 'user' ? `${name}@example.org` : null,
    roles,
    disabled: false,
    created_at: T,
    updated_at: T,
    ...extra,
  };
}

export const me = account(1, 'user', 'ada', ['admin']);

export const accounts: Account[] = [
  me,
  account(2, 'user', 'bob', ['data-viewer']),
  account(3, 'job', 'wd-persons', ['data-viewer', 'data-editor']),
  account(4, 'job', 'regime-data', ['data-viewer', 'policy-editor']),
  account(5, 'job', 'abgeordnetenwatch', ['data-viewer'], { disabled: true }),
];

export function rule(
  code: string,
  quote: string | null,
  position_types: RuleLink[],
  extra: Partial<RuleRead> = {},
): RuleRead {
  return {
    code,
    regime_code: 'EU-AMLR',
    label: `Rule ${code}`,
    citation: null,
    quote,
    levels: ['national'],
    min_population: null,
    after_office_minimum: 365,
    after_office_maximum: null,
    scope: 'domestic',
    created_at: T,
    updated_at: T,
    changed_at: T,
    position_types,
    ...extra,
  };
}

export const regimes: Regime[] = [
  {
    code: 'EU-AMLR',
    label: 'EU Anti-Money Laundering Regulation',
    summary: null,
    description: null,
    issuer_id: 7,
    source_url: 'https://eur-lex.europa.eu/eli/reg/2024/1624/oj',
    created_at: T,
    updated_at: T,
    changed_at: T,
  },
  {
    code: 'FATF',
    label: 'FATF Recommendation 12',
    summary: null,
    description: null,
    issuer_id: 8,
    source_url: null,
    created_at: T,
    updated_at: T,
    changed_at: T,
  },
];

export const rules: RuleRead[] = [
  rule('EU-AMLR-EXECUTIVE', 'heads of State, ministers;', [
    { type: 'government.minister', note: 'deputy ministers too' },
    { type: 'head_of_state', note: null },
  ]),
  rule('EU-AMLR-DEPUTY', 'heads of State, ministers;', []),
];

export const typeLabels = new Map([
  ['government.minister', 'Minister'],
  ['head_of_state', 'Head of state'],
]);

function fact(
  id: number,
  value: string,
  extra: Partial<FactRead> = {},
): FactRead {
  return {
    id,
    namespace: 'mysociety-ep',
    key: 'member-bundestag',
    value,
    original_value: null,
    lang: null,
    source_url: null,
    origin: null,
    rank: 'unsourced',
    author: 3,
    created_at: T,
    updated_at: T,
    ...extra,
  };
}

export const positionFacts: FactsRead = {
  name: [
    fact(1, 'Member of the Bundestag', {
      lang: 'eng',
      rank: 'authority',
      source_url: 'https://www.bundestag.de/abgeordnete',
    }),
    fact(2, 'Mitglied des Deutschen Bundestages', {
      lang: 'deu',
      original_value: 'Mitglied des  Deutschen Bundestages ',
    }),
    fact(3, 'MdB', { rank: 'deprecated' }),
  ],
  country: [
    fact(4, 'de', {
      rank: 'derived',
      namespace: 'ep',
      key: '1204',
      original_value: 'territory:190',
    }),
  ],
  alias: [],
};

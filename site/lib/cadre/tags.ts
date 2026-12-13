// The cache tags of cadre's shared reads, one per list. A site write that changes
// a list expires its tag with `updateTag`; a list jobs or a deploy change expires
// on the timer.
export const TAGS = {
  languages: 'cadre-languages',
  properties: 'cadre-properties',
  accountNames: 'cadre-account-names',
  positionTypes: 'cadre-position-types',
} as const;

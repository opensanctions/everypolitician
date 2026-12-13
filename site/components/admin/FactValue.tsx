import Code from '@/components/admin/Code';
import ExternalLink from '@/components/admin/ExternalLink';
import TerritoryLink from '@/components/admin/TerritoryLink';
import type { TerritoryDetail } from '@/lib/cadre/types';

/**
 * Show one fact's value as its property's type reads best.
 *
 * A URL opens in a new tab, and a country names its territory. A country code no
 * territory has, as when a historical code meets territories that lack it, shows as
 * the code itself. Every other type is its text.
 */
export default function FactValue({
  value,
  type,
  territories,
}: {
  value: string;
  /** The FollowTheMoney type of the fact's property, from `listProperties`. */
  type: string | undefined;
  /** Territories by their code, for country values. */
  territories: Record<string, TerritoryDetail>;
}) {
  if (type === 'url') return <ExternalLink href={value} />;
  if (type === 'country') {
    const territory = territories[value];
    if (territory) return <TerritoryLink territory={territory} />;
    return <Code title="No territory has this code">{value}</Code>;
  }
  return value;
}

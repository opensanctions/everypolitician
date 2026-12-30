import Link from 'next/link';

import TerritoryName from '@/components/admin/TerritoryName';
import { territoryHref } from '@/lib/admin/paths';
import type { TerritoryDetail } from '@/lib/cadre/types';

/** Name a territory, its code before its label, as a link to its page. */
export default function TerritoryLink({
  territory,
}: {
  territory: Pick<TerritoryDetail, 'id' | 'code' | 'label'>;
}) {
  return (
    <Link href={territoryHref(territory.id)}>
      <TerritoryName territory={territory} />
    </Link>
  );
}

import Link from 'next/link';

import { positionHref } from '@/lib/admin/paths';
import type { PositionRead } from '@/lib/cadre/types';

/** Name a position by its label, as a link to its page. */
export default function PositionLink({
  position,
}: {
  position: Pick<PositionRead, 'id' | 'label'>;
}) {
  return <Link href={positionHref(position.id)}>{position.label}</Link>;
}

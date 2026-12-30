import Link from 'next/link';

import { bodyHref } from '@/lib/admin/paths';
import type { BodyRead } from '@/lib/cadre/types';

/** Name a body by its label, as a link to its page. */
export default function BodyLink({
  body,
}: {
  body: Pick<BodyRead, 'id' | 'label'>;
}) {
  return <Link href={bodyHref(body.id)}>{body.label}</Link>;
}

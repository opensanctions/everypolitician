'use client';

import { useRouter } from 'next/navigation';

import ActionDialog from '@/components/admin/ActionDialog';
import type { Action } from '@/components/admin/ActionForm';
import { formatRef } from '@/lib/cadre/format';

/**
 * Ask to merge two resources of one kind, over the Similar tab it was opened from.
 *
 * The body is the comparison the page builds; cadre keeps the lower id, so `kept`
 * is that one whichever page the dialog opened on. A rule that keeps the two apart
 * shows as cadre's sentence. On success it goes to `done`'s page, the survivor's;
 * closing goes to `closeHref`, the tab without the dialog.
 */
export default function MergeDialog({
  noun,
  kept,
  gone,
  action,
  closeHref,
  children,
}: React.PropsWithChildren<{
  noun: string;
  kept: number;
  gone: number;
  action: Action;
  closeHref: string;
}>) {
  const router = useRouter();
  return (
    <ActionDialog
      title={`Merge 2 ${noun}`}
      size="xl"
      submit={`Merge into ${formatRef(kept)}`}
      notePlaceholder="Why they are one, such as the source both copy"
      hidden={{ kept: String(kept), gone: String(gone) }}
      action={action}
      onDone={(done) => router.replace(done.href ?? closeHref)}
      onCancel={() => router.replace(closeHref, { scroll: false })}
    >
      {children}
    </ActionDialog>
  );
}

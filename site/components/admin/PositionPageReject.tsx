'use client';

import { useState } from 'react';
import { Button } from 'react-bootstrap';
import { Trash } from 'react-bootstrap-icons';

import { rejectPositionPageAction } from '@/app/(admin)/admin/positions/[id]/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import Hint from '@/components/admin/Hint';
import { formatUrl } from '@/lib/cadre/format';
import type { PositionPage } from '@/lib/cadre/types';

/** Confirm that a page does not describe its position, so it is never read for it. */
export default function PositionPageReject({ page }: { page: PositionPage }) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return (
    <>
      <Hint text="Reject page">
        <Button
          variant="link"
          size="sm"
          className="p-0 text-body-secondary"
          aria-label={`Reject ${page.url}`}
          onClick={() => setOpen(true)}
        >
          <Trash aria-hidden="true" />
        </Button>
      </Hint>
      {open && (
        <ActionDialog
          title="Reject page"
          submit="Reject page"
          danger
          notePlaceholder="Why the page does not describe this position"
          hidden={{
            id: String(page.position_id),
            page_id: String(page.id),
          }}
          action={rejectPositionPageAction}
          onDone={close}
          onCancel={close}
        >
          <p className="mb-0">
            Reject <strong>{formatUrl(page.url)}</strong>? It stays listed as
            rejected and is not read for holders.
          </p>
        </ActionDialog>
      )}
    </>
  );
}

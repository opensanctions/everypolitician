'use client';

import { useState } from 'react';
import { Button, FormCheck } from 'react-bootstrap';

import { decidePersonAction } from '@/app/(admin)/admin/people/[id]/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import StatusText from '@/components/admin/StatusText';
import type { PersonDecision } from '@/lib/cadre/persons';
import type { PersonStatus } from '@/lib/cadre/types';

const DECISIONS: Record<
  PersonDecision,
  { label: string; text: string; submit: string }
> = {
  restrict: {
    label: 'Restrict',
    text: 'While a dispute is open. Data is kept but hidden from non-admins, lists and the export. Reconcile still finds the person, and writes still land.',
    submit: 'Restrict person',
  },
  suppress: {
    label: 'Suppress',
    text: 'After an upheld objection or erasure. Deletes facts and label now and refuses later writes. Records and tenures stay. Release does not restore data.',
    submit: 'Suppress person',
  },
  release: {
    label: 'Release',
    text: 'Lift the decision. The person takes the status their tenures and life dates give today.',
    submit: 'Release person',
  },
};

// Release lifts a decision, so only a decided person is offered it; a suppressed
// person's data is already gone, so restricting them would hold nothing back.
const OFFERED: Record<PersonStatus, PersonDecision[]> = {
  active: ['restrict', 'suppress'],
  pending: ['restrict', 'suppress'],
  removed: ['restrict', 'suppress'],
  restricted: ['release', 'suppress'],
  suppressed: ['release'],
};

/**
 * Restrict or suppress a person, or release them, from their page's toolbar.
 *
 * Admin alone decides about a person's data; the decision outranks the status
 * cadre computes until it is released.
 */
export default function PersonRemove({
  id,
  name,
  status,
}: {
  id: number;
  name: string;
  status: PersonStatus;
}) {
  const [open, setOpen] = useState(false);
  const offered = OFFERED[status];
  const [decision, setDecision] = useState(offered[0]);
  return (
    <>
      <Button size="sm" variant="outline-warning" onClick={() => setOpen(true)}>
        Remove…
      </Button>
      {open && (
        <ActionDialog
          title={`Remove ${name}`}
          submit={DECISIONS[decision].submit}
          danger={decision === 'suppress'}
          notePlaceholder="Ticket or case reference, and the ground for the decision"
          hidden={{ id: String(id), decision }}
          action={decidePersonAction}
          onDone={() => setOpen(false)}
          onCancel={() => setOpen(false)}
        >
          <div>
            Current status: <StatusText status={status} />{' '}
            <span className="small text-body-secondary">
              {status === 'restricted' || status === 'suppressed'
                ? 'decided by an admin'
                : 'computed from tenures and life dates'}
            </span>
          </div>
          <div role="radiogroup" aria-label="Decision">
            {offered.map((key) => (
              <FormCheck
                key={key}
                type="radio"
                id={`person-${key}`}
                name="decision-choice"
                checked={decision === key}
                onChange={() => setDecision(key)}
                label={
                  <>
                    <strong>{DECISIONS[key].label}</strong>
                    <div className="small text-body-secondary">
                      {DECISIONS[key].text}
                    </div>
                  </>
                }
              />
            ))}
          </div>
          <p className="mb-0 small text-body-secondary">
            A restricted or suppressed person can’t be merged or deleted.
          </p>
        </ActionDialog>
      )}
    </>
  );
}

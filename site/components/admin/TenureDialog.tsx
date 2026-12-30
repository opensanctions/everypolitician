'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { Button, ModalBody, ModalFooter } from 'react-bootstrap';

import { deleteTenureAction } from '@/app/(admin)/admin/tenures/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import Dialog from '@/components/admin/Dialog';
import FactsAddForm from '@/components/admin/FactsAddForm';
import FactsTable from '@/components/admin/FactsTable';
import { Field, Fields } from '@/components/admin/Fields';
import PartialDate from '@/components/admin/PartialDate';
import PersonLink from '@/components/admin/PersonLink';
import Picked from '@/components/admin/Picked';
import PositionLink from '@/components/admin/PositionLink';
import RecordRef from '@/components/admin/RecordRef';
import StatusText from '@/components/admin/StatusText';
import { formatRecord, formatRef } from '@/lib/cadre/format';
import type { TenureView } from '@/lib/cadre/tenures';

const EARLIEST = 'the earliest of the most precise values';
const LATEST = 'the latest of the most precise values';

/**
 * Show one tenure over the list it was opened from: who held what, when, and the
 * facts that say so.
 *
 * Its dates and status are picked from its facts, so a data editor changes them by
 * adding, retiring or deprecating facts here; they may also delete the tenure.
 * Closing goes to `closeHref`, the list without the dialog.
 */
export default function TenureDialog({
  view: { tenure, person, position, authors, values, edit },
  closeHref,
}: {
  view: TenureView;
  closeHref: string;
}) {
  const router = useRouter();
  const [deleting, setDeleting] = useState(false);
  const close = () => router.replace(closeHref, { scroll: false });

  return (
    <Dialog
      title={
        <>
          Tenure:{' '}
          {person ? (
            <PersonLink person={person} />
          ) : (
            <RecordRef record={tenure.person} />
          )}{' '}
          <span className="text-body-secondary">as</span>{' '}
          {position ? (
            <PositionLink position={position} />
          ) : (
            <RecordRef record={tenure.position} />
          )}
        </>
      }
      subject={formatRef(tenure.id)}
      size="xl"
      onHide={close}
    >
      <ModalBody className="d-flex flex-column gap-4">
        <Fields>
          <Field label="Start">
            <PartialDate value={tenure.start_date} />
            <Picked from={`Picked from the startDate facts: ${EARLIEST}`} />
          </Field>
          <Field label="End">
            <PartialDate
              value={tenure.end_date}
              missing={tenure.status === 'current' ? 'open' : 'unknown'}
            />
            <Picked from={`Picked from the endDate facts: ${LATEST}`} />
          </Field>
          <Field label="Term">
            <PartialDate value={tenure.term_start} />
            {' – '}
            <PartialDate value={tenure.term_end} />
            <Picked
              from={`Picked from the periodStart and periodEnd facts: ${EARLIEST} for its start, ${LATEST} for its end`}
            />
          </Field>
          <Field label="Declaration">
            <PartialDate value={tenure.declaration_date} missing="none" />
            <Picked from={`Picked from the declarationDate facts: ${LATEST}`} />
          </Field>
          <Field label="Status">
            <StatusText status={tenure.status} />
            <Picked from="Picked from the Occupancy date facts and the holder’s death; a status no date contradicts stays as written" />
          </Field>
        </Fields>
        <FactsTable
          facts={tenure.facts}
          authors={authors}
          values={values}
          edit={edit ? { resource: 'tenure', me: edit.me } : undefined}
        />
        {edit && (
          <FactsAddForm
            layout="inline"
            resource="tenure"
            records={tenure.records}
            properties={edit.properties}
            languages={edit.languages}
          />
        )}
        <div className="d-flex flex-wrap gap-2 small text-body-secondary">
          <span>Records</span>
          {tenure.records.map((record) => (
            <RecordRef key={formatRecord(record)} record={record} />
          ))}
        </div>
      </ModalBody>
      {edit && (
        // Delete sits on the left, away from the add form's submit button above it.
        <ModalFooter className="justify-content-start">
          <Button variant="outline-danger" onClick={() => setDeleting(true)}>
            Delete tenure
          </Button>
        </ModalFooter>
      )}
      {deleting && (
        <ActionDialog
          title="Delete tenure"
          subject={formatRef(tenure.id)}
          submit="Delete"
          danger
          notePlaceholder="Why it goes"
          hidden={{ id: String(tenure.id) }}
          action={deleteTenureAction}
          onDone={close}
          onCancel={() => setDeleting(false)}
        >
          <p className="mb-0">
            The tenure goes with its records and facts. A job whose source still
            has this term writes it again.
          </p>
        </ActionDialog>
      )}
    </Dialog>
  );
}

'use client';

import { useRouter } from 'next/navigation';
import { useId, useState, useSyncExternalStore } from 'react';
import {
  Button,
  Modal,
  ModalBody,
  ModalFooter,
  ModalHeader,
  ModalTitle,
} from 'react-bootstrap';

import { writeFactsAction } from '@/app/(admin)/admin/facts/actions';
import { deleteTenureAction } from '@/app/(admin)/admin/tenures/actions';
import ActionDialog, { focusDialog } from '@/components/admin/ActionDialog';
import ActionForm from '@/components/admin/ActionForm';
import FactsForm, { useFactRows } from '@/components/admin/FactsForm';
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
import styles from '@/styles/admin/TenureDialog.module.scss';

const EARLIEST = 'the earliest of the most precise values';
const LATEST = 'the latest of the most precise values';

const noSubscription = () => () => {};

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
  const titleId = useId();
  const rows = useFactRows();
  const [added, setAdded] = useState(0);
  const [deleting, setDeleting] = useState(false);
  const close = () => router.replace(closeHref, { scroll: false });
  const count = rows.ids.length === 1 ? '1 fact' : `${rows.ids.length} facts`;
  // A page opened at a tenure's URL renders on the server, where a dialog's portal
  // has nowhere to go; it opens once the page runs in the browser.
  const inBrowser = useSyncExternalStore(
    noSubscription,
    () => true,
    () => false,
  );
  if (!inBrowser) return null;

  return (
    <Modal
      show
      size="xl"
      onHide={close}
      aria-labelledby={titleId}
      autoFocus={false}
      onEntered={focusDialog}
    >
      <ModalHeader closeButton>
        <ModalTitle id={titleId} className={styles.title}>
          Tenure:{' '}
          {person ? (
            <PersonLink person={person} />
          ) : (
            <RecordRef record={tenure.person} />
          )}{' '}
          <span className={styles.as}>as</span>{' '}
          {position ? (
            <PositionLink position={position} />
          ) : (
            <RecordRef record={tenure.position} />
          )}
        </ModalTitle>
        <span className={styles.subject}>{formatRef(tenure.id)}</span>
      </ModalHeader>
      <ModalBody className={styles.body}>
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
          <ActionForm
            key={added}
            submit={`Add ${count}`}
            notePlaceholder="How these were found"
            hidden={{ resource: 'tenure' }}
            action={writeFactsAction}
            onDone={() => {
              rows.reset();
              setAdded(added + 1);
            }}
          >
            <FactsForm
              rows={rows}
              records={tenure.records}
              properties={edit.properties}
              languages={edit.languages}
            />
          </ActionForm>
        )}
        <div className={styles.records}>
          <span>Records</span>
          {tenure.records.map((record) => (
            <RecordRef key={formatRecord(record)} record={record} />
          ))}
        </div>
      </ModalBody>
      {edit && (
        <ModalFooter className={styles.footer}>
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
    </Modal>
  );
}

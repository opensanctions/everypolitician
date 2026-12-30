'use client';

import { useState } from 'react';
import { Button, FormCheck } from 'react-bootstrap';
import { Trash } from 'react-bootstrap-icons';

import {
  deprecateFactAction,
  retireFactAction,
} from '@/app/(admin)/admin/facts/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import Code from '@/components/admin/Code';
import AccountName from '@/components/admin/AccountName';
import Hint from '@/components/admin/Hint';
import type { FactResource } from '@/lib/cadre/facts';
import type { FactRead } from '@/lib/cadre/types';
import { formatRecord } from '@/lib/cadre/format';

type How = 'retire' | 'deprecate';

/**
 * Take one value out of picking from its row: retire it, or deprecate it as false.
 *
 * Retiring is enough for a value that is no longer stated, but the job that wrote
 * it writes it again while its source has it; deprecating keeps it out for good.
 * On a deprecated row the same button undoes that, by retiring the row.
 */
export default function FactRemove({
  resource,
  property,
  propertyLabel,
  langLabel,
  fact,
  author,
  mine,
}: {
  resource: FactResource;
  property: string;
  propertyLabel?: string;
  langLabel?: string;
  fact: FactRead;
  author: string | undefined;
  mine: boolean;
}) {
  const [open, setOpen] = useState(false);
  const deprecated = fact.rank === 'deprecated';
  const [how, setHow] = useState<How>(mine ? 'retire' : 'deprecate');
  const title = deprecated ? 'Undo deprecation' : 'Remove value';
  const submit = deprecated
    ? 'Undo deprecation'
    : how === 'retire'
      ? 'Retire'
      : 'Deprecate';
  return (
    <>
      <Hint text={deprecated ? title : 'Retire or deprecate'}>
        <Button
          variant="link"
          size="sm"
          className="p-0 text-body-secondary"
          aria-label={`${title}: ${fact.value}`}
          onClick={() => setOpen(true)}
        >
          <Trash aria-hidden="true" />
        </Button>
      </Hint>
      {open && (
        <ActionDialog
          title={title}
          submit={submit}
          danger={!deprecated}
          notePlaceholder={
            how === 'deprecate' ? 'Why it is false' : 'Why it goes'
          }
          hidden={{
            id: String(fact.id),
            resource,
            record: formatRecord(fact),
            property,
            value: fact.value,
            lang: fact.lang ?? '',
            source_url: fact.source_url ?? '',
          }}
          action={
            !deprecated && how === 'deprecate'
              ? deprecateFactAction
              : retireFactAction
          }
          onDone={() => setOpen(false)}
          onCancel={() => setOpen(false)}
        >
          <div className="py-2 px-3 bg-body-tertiary rounded">
            <div>
              <Code title={propertyLabel}>{property}</Code>{' '}
              <strong>{fact.value}</strong>{' '}
              {fact.lang && <Code title={langLabel}>{fact.lang}</Code>}
            </div>
            <div className="small text-body-secondary">
              by <AccountName id={fact.author} name={author} /> · {fact.rank}
            </div>
          </div>
          {deprecated ? (
            <p className="mb-0">
              Deprecated: kept so no import brings it back. Undoing it retires
              this fact; the value is picked again wherever another source still
              states it.
            </p>
          ) : (
            <div role="radiogroup" aria-label="How to remove it">
              <FormCheck
                type="radio"
                id="fact-retire"
                name="how-choice"
                checked={how === 'retire'}
                onChange={() => setHow('retire')}
                label={
                  <>
                    <strong>Retire</strong>
                    <div className="small text-body-secondary">
                      No longer stated. Leaves picking and the export.
                      {!mine &&
                        ' If a job wrote it, the job writes it again on its next run while its source has it.'}
                    </div>
                  </>
                }
              />
              <FormCheck
                type="radio"
                id="fact-deprecate"
                name="how-choice"
                checked={how === 'deprecate'}
                onChange={() => setHow('deprecate')}
                label={
                  <>
                    <strong>Deprecate</strong>
                    <div className="small text-body-secondary">
                      Known to be false. Kept with rank deprecated, so no import
                      brings it back.
                      {!mine &&
                        ' Writes the value again as you, deprecated; that drops every copy from picking.'}
                    </div>
                  </>
                }
              />
            </div>
          )}
        </ActionDialog>
      )}
    </>
  );
}

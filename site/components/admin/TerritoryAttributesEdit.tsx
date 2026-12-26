'use client';

import { useState } from 'react';
import { FormControl, FormLabel, FormSelect, FormText } from 'react-bootstrap';

import { writeTerritoryAction } from '@/app/(admin)/admin/territories/[id]/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import EditButton from '@/components/admin/EditButton';
import { formatRef, LEVELS, TERRITORY_STATUSES } from '@/lib/cadre/format';
import type { Level, Status } from '@/lib/cadre/types';

type Field = 'code' | 'level' | 'status';

/**
 * Set a territory's code, level and status in one write, from any of their pencils.
 *
 * Each of the three header fields opens the same dialog, focused on its own input.
 */
export default function TerritoryAttributesEdit({
  territory,
  focus,
}: {
  territory: { id: number; code: string | null; level: Level; status: Status };
  focus: Field;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <EditButton label={`Change ${focus}`} onClick={() => setOpen(true)} />
      {open && (
        <ActionDialog
          title="Territory attributes"
          subject={formatRef(territory.id)}
          submit="Save"
          notePlaceholder="Why the territory changes; saved in its history"
          hidden={{ id: String(territory.id) }}
          action={writeTerritoryAction}
          onDone={() => setOpen(false)}
          onCancel={() => setOpen(false)}
        >
          <div>
            <FormLabel htmlFor="territory-code">Code</FormLabel>
            <FormControl
              id="territory-code"
              name="code"
              className="font-monospace"
              data-autofocus={focus === 'code' || undefined}
              defaultValue={territory.code ?? ''}
            />
            <FormText>
              rigour’s code, such as de-bw. Finer units have none.
            </FormText>
          </div>
          <div>
            <FormLabel htmlFor="territory-level">Level</FormLabel>
            <FormSelect
              id="territory-level"
              name="level"
              data-autofocus={focus === 'level' || undefined}
              defaultValue={territory.level}
            >
              {LEVELS.map((level) => (
                <option key={level}>{level}</option>
              ))}
            </FormSelect>
          </div>
          <div>
            <FormLabel htmlFor="territory-status">Status</FormLabel>
            <FormSelect
              id="territory-status"
              name="status"
              data-autofocus={focus === 'status' || undefined}
              defaultValue={territory.status}
            >
              {TERRITORY_STATUSES.map((status) => (
                <option key={status}>{status}</option>
              ))}
            </FormSelect>
          </div>
        </ActionDialog>
      )}
    </>
  );
}

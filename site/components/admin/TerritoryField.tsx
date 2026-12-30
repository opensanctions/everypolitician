'use client';

import { useId } from 'react';
import { FormLabel } from 'react-bootstrap';

import {
  searchTerritoriesAction,
  type TerritoryOption,
} from '@/app/(admin)/admin/territories/actions';
import PickList, { type PickOption } from '@/components/admin/PickList';
import SearchInput from '@/components/admin/SearchInput';
import { searchEmpty, useSearch } from '@/components/admin/useSearch';

function asOption(territory: TerritoryOption): PickOption {
  return {
    key: String(territory.id),
    code: territory.code,
    label: territory.label,
    detail:
      territory.status === 'active'
        ? territory.level
        : `${territory.level}, ${territory.status}`,
    muted: territory.status !== 'active',
  };
}

/**
 * Pick a territory beside a form's other fields, searching cadre as the user types.
 *
 * For a form that needs a territory to write at all, such as a new position. The
 * picked territory stays listed until a search replaces the list, and goes to the
 * form as its `territory` field, the territory's id.
 */
export default function TerritoryField({
  value,
  onChange,
}: {
  value: TerritoryOption | null;
  onChange: (territory: TerritoryOption) => void;
}) {
  const search = useSearch(searchTerritoriesAction);
  const id = useId();
  const shown = search.query.trim() ? search.hits : value ? [value] : [];
  return (
    <div>
      <FormLabel htmlFor={id}>Territory</FormLabel>
      <div className="d-flex flex-column gap-2">
        <SearchInput
          id={id}
          label="Search territories"
          placeholder="Search names, codes and record keys"
          value={search.query}
          onChange={search.setQuery}
        />
        {shown.length === 0 ? (
          <p className="m-0 text-body-secondary">
            {searchEmpty(search, 'a name, code or record key', 'territory')}
          </p>
        ) : (
          <PickList
            options={shown.map(asOption)}
            picked={value && String(value.id)}
            onPick={(key) => {
              const picked = shown.find((t) => String(t.id) === key);
              if (picked) onChange(picked);
            }}
          />
        )}
      </div>
      <input type="hidden" name="territory" value={value?.id ?? ''} />
    </div>
  );
}

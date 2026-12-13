import Link from 'next/link';

import { mergePersonsAction } from '@/app/(admin)/admin/people/[id]/actions';
import { Compare, CompareRow } from '@/components/admin/Compare';
import DataTable from '@/components/admin/DataTable';
import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import MergeDialog from '@/components/admin/MergeDialog';
import Num from '@/components/admin/Num';
import PartialDate from '@/components/admin/PartialDate';
import PersonLink from '@/components/admin/PersonLink';
import StatusText from '@/components/admin/StatusText';
import { personHref } from '@/lib/admin/paths';
import { ints, viewHref, type SearchValue } from '@/lib/admin/view';
import { getMe } from '@/lib/cadre/accounts';
import { listAll, searchLike } from '@/lib/cadre/client';
import { listComparedFacts } from '@/lib/cadre/facts';
import { formatRecord } from '@/lib/cadre/format';
import { labelsFor } from '@/lib/cadre/labels';
import { loadPerson } from '@/lib/cadre/persons';
import { canEditData } from '@/lib/cadre/roles';
import type { PersonDetail, PersonHit, TenureRead } from '@/lib/cadre/types';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function PersonSimilarPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadPerson((await params).id);
  if ('refused' in loaded) return null;
  const person = loaded.item;
  const [me, hits] = await Promise.all([
    getMe(),
    searchLike<PersonHit>('/persons', person.id),
  ]);
  const editable = canEditData(me);
  const path = `${personHref(person.id)}similar/`;
  const [merge] = editable ? ints((await searchParams).merge) : [];

  return (
    <div className="d-flex flex-column gap-2">
      <p className="mb-0 small text-body-secondary">
        People whose names, records or positions look like this person&apos;s,
        best match first. Merging keeps the lower id and moves the other
        person&apos;s records, and the facts and tenures that name them, to it.
      </p>
      <Frame>
        <DataTable>
          <thead>
            <tr>
              <th>Name</th>
              <th>Born</th>
              <th>Died</th>
              <th>Status</th>
              <th>Records</th>
              <th>Score</th>
              {editable && (
                <th>
                  <span className="visually-hidden">Actions</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {hits.map((hit) => (
              <tr key={hit.id}>
                <td>
                  <PersonLink person={hit} />
                </td>
                <td>
                  <PartialDate value={hit.birth_date} />
                </td>
                <td>
                  <PartialDate value={hit.death_date} missing="no date" />
                </td>
                <td>
                  <StatusText status={hit.status} />
                </td>
                <td>
                  <Num value={hit.records.length} />
                </td>
                <td>
                  <Num value={hit.score} />
                </td>
                {editable && (
                  <td className="text-end">
                    <Link
                      href={viewHref(path, { merge: hit.id })}
                      scroll={false}
                      className="btn btn-sm btn-outline-secondary"
                    >
                      Merge…
                    </Link>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </DataTable>
        {hits.length === 0 && <EmptyState title="No similar people." />}
      </Frame>
      {merge !== undefined && (
        <PersonMerge person={person} other={merge} closeHref={path} />
      )}
    </div>
  );
}

async function positionLabels(person: PersonDetail): Promise<string[]> {
  const tenures = await listAll<TenureRead>('/tenures', { person: person.id });
  const { positions } = await labelsFor({
    positions: tenures.map((t) => t.position_id),
  });
  return [...positions.values()].map((p) => p.label);
}

async function PersonMerge({
  person,
  other,
  closeHref,
}: {
  person: PersonDetail;
  other: number;
  closeHref: string;
}) {
  const loaded = await loadPerson(String(other));
  if ('refused' in loaded || loaded.item.id === person.id) return null;
  const [kept, gone] = [person, loaded.item].sort((a, b) => a.id - b.id);
  const [facts, keptPositions, gonePositions] = await Promise.all([
    listComparedFacts('person', kept.facts, gone.facts),
    positionLabels(kept),
    positionLabels(gone),
  ]);
  const one = (value: string | null) => (value === null ? [] : [value]);
  return (
    <MergeDialog
      noun="people"
      kept={kept.id}
      gone={gone.id}
      action={mergePersonsAction}
      closeHref={closeHref}
    >
      <Compare sides={[kept, gone]}>
        <CompareRow
          label="Born"
          values={[one(kept.birth_date), one(gone.birth_date)]}
          code
        />
        <CompareRow
          label="Died"
          values={[one(kept.death_date), one(gone.death_date)]}
          code
        />
        <CompareRow label="Status" values={[[kept.status], [gone.status]]} />
        <CompareRow label="Positions" values={[keptPositions, gonePositions]} />
        {facts.map((row) => (
          <CompareRow key={row.label} label={row.label} values={row.values} />
        ))}
        <CompareRow
          label="Records"
          values={[
            kept.records.map(formatRecord),
            gone.records.map(formatRecord),
          ]}
          code
        />
      </Compare>
      <p className="mb-0">
        The records of {gone.label ?? 'the other person'} move to{' '}
        {kept.label ?? 'this person'}, and their facts and tenures follow. The
        dates and status are picked again from the facts of both.
      </p>
    </MergeDialog>
  );
}

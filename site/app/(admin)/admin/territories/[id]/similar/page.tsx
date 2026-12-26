import Link from 'next/link';

import { mergeTerritoriesAction } from '@/app/(admin)/admin/territories/[id]/actions';
import Code from '@/components/admin/Code';
import { Compare, CompareRow } from '@/components/admin/Compare';
import DataTable from '@/components/admin/DataTable';
import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import MergeDialog from '@/components/admin/MergeDialog';
import Num from '@/components/admin/Num';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import { territoryHref } from '@/lib/admin/paths';
import { ints, viewHref, type SearchValue } from '@/lib/admin/view';
import { getMe } from '@/lib/cadre/accounts';
import { countAll, searchLike } from '@/lib/cadre/client';
import { listComparedFacts } from '@/lib/cadre/facts';
import { formatNumber, formatRecord } from '@/lib/cadre/format';
import { labelsFor } from '@/lib/cadre/labels';
import { canEditPolicy } from '@/lib/cadre/roles';
import { loadTerritory } from '@/lib/cadre/territories';
import type { TerritoryDetail, TerritoryHit } from '@/lib/cadre/types';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function TerritorySimilarPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  const territory = loaded.item;
  const [me, hits] = await Promise.all([
    getMe(),
    searchLike<TerritoryHit>('/territories', territory.id),
  ]);
  const { territories } = await labelsFor({
    territories: hits.map((hit) => hit.parent_id),
  });
  const editable = canEditPolicy(me);
  const path = `${territoryHref(territory.id)}similar/`;
  const [merge] = editable ? ints((await searchParams).merge) : [];

  return (
    <div className="d-flex flex-column gap-2">
      <p className="mb-0 small text-body-secondary">
        Territories whose names or records look like this one&apos;s, best match
        first; those with the same parent rank higher. Merging keeps the lower
        id and moves the other territory&apos;s records, facts, children, bodies
        and positions to it.
      </p>
      <Frame>
        <DataTable>
          <thead>
            <tr>
              <th>Territory</th>
              <th>Level</th>
              <th>Part of</th>
              <th>Status</th>
              <th>Score</th>
              {editable && (
                <th>
                  <span className="visually-hidden">Actions</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {hits.map((hit) => {
              const parent =
                hit.parent_id === null
                  ? undefined
                  : territories.get(hit.parent_id);
              return (
                <tr key={hit.id}>
                  <td>
                    <TerritoryLink territory={hit} />
                  </td>
                  <td>
                    <Code>{hit.level}</Code>
                  </td>
                  <td>{parent && <TerritoryLink territory={parent} />}</td>
                  <td>
                    <StatusText status={hit.status} />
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
              );
            })}
          </tbody>
        </DataTable>
        {hits.length === 0 && <EmptyState title="No similar territories." />}
      </Frame>
      {merge !== undefined && (
        <TerritoryMerge territory={territory} other={merge} closeHref={path} />
      )}
    </div>
  );
}

async function TerritoryMerge({
  territory,
  other,
  closeHref,
}: {
  territory: TerritoryDetail;
  other: number;
  closeHref: string;
}) {
  const loaded = await loadTerritory(String(other));
  if ('refused' in loaded || loaded.item.id === territory.id) return null;
  const [kept, gone] = [territory, loaded.item].sort((a, b) => a.id - b.id);
  const [facts, labels, keptChildren, goneChildren] = await Promise.all([
    listComparedFacts('territory', kept.facts, gone.facts),
    labelsFor({ territories: [kept.parent_id, gone.parent_id] }),
    countAll('/territories', { parent: kept.id }),
    countAll('/territories', { parent: gone.id }),
  ]);
  const one = (value: string | number | null | undefined) =>
    value === null || value === undefined ? [] : [String(value)];
  const parent = (t: TerritoryDetail) =>
    one(
      t.parent_id === null ? null : labels.territories.get(t.parent_id)?.label,
    );
  return (
    <MergeDialog
      noun="territories"
      kept={kept.id}
      gone={gone.id}
      action={mergeTerritoriesAction}
      closeHref={closeHref}
    >
      <Compare sides={[kept, gone]}>
        <CompareRow
          label="Code"
          values={[one(kept.code), one(gone.code)]}
          code
        />
        <CompareRow label="Level" values={[[kept.level], [gone.level]]} code />
        <CompareRow
          label="Country"
          values={[
            [kept.is_country ? 'yes' : 'no'],
            [gone.is_country ? 'yes' : 'no'],
          ]}
        />
        <CompareRow label="Part of" values={[parent(kept), parent(gone)]} />
        <CompareRow label="Status" values={[[kept.status], [gone.status]]} />
        <CompareRow
          label="Population"
          values={[one(kept.population), one(gone.population)]}
        />
        <CompareRow
          label="Children"
          values={[[formatNumber(keptChildren)], [formatNumber(goneChildren)]]}
          unmarked
        />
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
        The records of {gone.label} move to {kept.label}, its facts follow, and
        its children, bodies and positions become {kept.label}&apos;s. Its code,
        parent and population are kept where set, and filled from the other
        where not. A territory of rigour&apos;s is never merged away.
      </p>
    </MergeDialog>
  );
}

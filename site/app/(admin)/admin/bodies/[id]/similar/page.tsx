import Link from 'next/link';

import { mergeBodiesAction } from '@/app/(admin)/admin/bodies/[id]/actions';
import BodyLink from '@/components/admin/BodyLink';
import BodyTypeName from '@/components/admin/BodyTypeName';
import { Compare, CompareRow } from '@/components/admin/Compare';
import DataTable from '@/components/admin/DataTable';
import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import MergeDialog from '@/components/admin/MergeDialog';
import Num from '@/components/admin/Num';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import { bodyHref } from '@/lib/admin/paths';
import { ints, viewHref, type SearchValue } from '@/lib/admin/view';
import { getMe } from '@/lib/cadre/accounts';
import { loadBody } from '@/lib/cadre/bodies';
import { countAll, searchLike } from '@/lib/cadre/client';
import { listComparedFacts } from '@/lib/cadre/facts';
import { formatNumber, formatRecord } from '@/lib/cadre/format';
import { labelsFor } from '@/lib/cadre/labels';
import { canEditData } from '@/lib/cadre/roles';
import type { BodyDetail, BodyHit } from '@/lib/cadre/types';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function BodySimilarPage({ params, searchParams }: Props) {
  const loaded = await loadBody((await params).id);
  if ('refused' in loaded) return null;
  const body = loaded.item;
  const [me, hits] = await Promise.all([
    getMe(),
    searchLike<BodyHit>('/bodies', body.id),
  ]);
  const { territories, bodies } = await labelsFor({
    territories: hits.map((hit) => hit.territory_id),
    bodies: hits.map((hit) => hit.parent_id),
  });
  const editable = canEditData(me);
  const path = `${bodyHref(body.id)}similar/`;
  const [merge] = editable ? ints((await searchParams).merge) : [];

  return (
    <div className="d-flex flex-column gap-2">
      <p className="mb-0 small text-body-secondary">
        Bodies whose names or records look like this one&apos;s, best match
        first; those with the same parent, type or positions rank higher.
        Merging keeps the lower id and moves the other body&apos;s records,
        facts, positions and sub-bodies to it.
      </p>
      <Frame>
        <DataTable>
          <thead>
            <tr>
              <th>Body</th>
              <th>Type</th>
              <th>Territory</th>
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
              const territory = territories.get(hit.territory_id);
              const parent =
                hit.parent_id === null ? undefined : bodies.get(hit.parent_id);
              return (
                <tr key={hit.id}>
                  <td>
                    <BodyLink body={hit} />
                  </td>
                  <td>
                    <BodyTypeName code={hit.body_type_code} />
                  </td>
                  <td>
                    {territory && <TerritoryLink territory={territory} />}
                  </td>
                  <td>{parent && <BodyLink body={parent} />}</td>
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
        {hits.length === 0 && <EmptyState title="No similar bodies." />}
      </Frame>
      {merge !== undefined && (
        <BodyMerge body={body} other={merge} closeHref={path} />
      )}
    </div>
  );
}

async function BodyMerge({
  body,
  other,
  closeHref,
}: {
  body: BodyDetail;
  other: number;
  closeHref: string;
}) {
  const loaded = await loadBody(String(other));
  if ('refused' in loaded || loaded.item.id === body.id) return null;
  const [kept, gone] = [body, loaded.item].sort((a, b) => a.id - b.id);
  const [facts, labels, keptPositions, gonePositions] = await Promise.all([
    listComparedFacts('body', kept.facts, gone.facts),
    labelsFor({
      territories: [
        kept.territory_id,
        gone.territory_id,
        kept.receiving_territory_id,
        gone.receiving_territory_id,
      ],
      bodies: [kept.parent_id, gone.parent_id],
    }),
    countAll('/positions', { body: kept.id }),
    countAll('/positions', { body: gone.id }),
  ]);
  const one = (value: string | number | null | undefined) =>
    value === null || value === undefined ? [] : [String(value)];
  const territory = (id: number | null) =>
    one(id === null ? null : labels.territories.get(id)?.label);
  const parent = (b: BodyDetail) =>
    one(b.parent_id === null ? null : labels.bodies.get(b.parent_id)?.label);
  return (
    <MergeDialog
      noun="bodies"
      kept={kept.id}
      gone={gone.id}
      action={mergeBodiesAction}
      closeHref={closeHref}
    >
      <Compare sides={[kept, gone]}>
        <CompareRow
          label="Type"
          values={[one(kept.body_type_code), one(gone.body_type_code)]}
          code
        />
        <CompareRow
          label="Territory"
          values={[territory(kept.territory_id), territory(gone.territory_id)]}
        />
        <CompareRow
          label="Receiving territory"
          values={[
            territory(kept.receiving_territory_id),
            territory(gone.receiving_territory_id),
          ]}
        />
        <CompareRow label="Part of" values={[parent(kept), parent(gone)]} />
        <CompareRow label="Status" values={[[kept.status], [gone.status]]} />
        <CompareRow
          label="Expected size"
          values={[one(kept.expected_size), one(gone.expected_size)]}
        />
        <CompareRow
          label="Positions"
          values={[
            [formatNumber(keptPositions)],
            [formatNumber(gonePositions)],
          ]}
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
        its positions and sub-bodies become {kept.label}&apos;s. Its type,
        territory, accreditation, parent and size are kept where set, and filled
        from the other where not.
      </p>
    </MergeDialog>
  );
}

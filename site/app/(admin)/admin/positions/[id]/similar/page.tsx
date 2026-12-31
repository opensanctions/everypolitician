import Link from 'next/link';

import { mergePositionsAction } from '@/app/(admin)/admin/positions/[id]/actions';
import BodyLink from '@/components/admin/BodyLink';
import { Compare, CompareRow } from '@/components/admin/Compare';
import DataTable from '@/components/admin/DataTable';
import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import MergeDialog from '@/components/admin/MergeDialog';
import Num from '@/components/admin/Num';
import PositionLink from '@/components/admin/PositionLink';
import PositionTypeName from '@/components/admin/PositionTypeName';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import { positionHref } from '@/lib/admin/paths';
import { ints, viewHref, type SearchValue } from '@/lib/admin/view';
import { getMe } from '@/lib/cadre/accounts';
import { countAll, searchLike } from '@/lib/cadre/client';
import { listComparedFacts } from '@/lib/cadre/facts';
import { formatNumber, formatRecord } from '@/lib/cadre/format';
import { labelsFor } from '@/lib/cadre/labels';
import { loadPosition } from '@/lib/cadre/positions';
import { canEditData } from '@/lib/cadre/roles';
import type { PositionDetail, PositionHit } from '@/lib/cadre/types';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function PositionSimilarPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadPosition((await params).id);
  if ('refused' in loaded) return null;
  const position = loaded.item;
  const [me, hits] = await Promise.all([
    getMe(),
    searchLike<PositionHit>('/positions', position.id),
  ]);
  const { territories, bodies } = await labelsFor({
    territories: hits.map((hit) => hit.territory_id),
    bodies: hits.map((hit) => hit.body_id),
  });
  const editable = canEditData(me);
  const path = `${positionHref(position.id)}similar/`;
  const [merge] = editable ? ints((await searchParams).merge) : [];

  return (
    <div className="d-flex flex-column gap-2">
      <p className="mb-0 small text-body-secondary">
        Positions whose names or records look like this one&apos;s, best match
        first; those in the same body or of the same type rank higher. Merging
        keeps the lower id and moves the other position&apos;s records, and the
        facts and tenures that name them, to it.
      </p>
      <Frame>
        <DataTable>
          <thead>
            <tr>
              <th>Position</th>
              <th>Type</th>
              <th>Territory</th>
              <th>Body</th>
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
              const body =
                hit.body_id === null ? undefined : bodies.get(hit.body_id);
              return (
                <tr key={hit.id}>
                  <td>
                    <PositionLink position={hit} />
                  </td>
                  <td>
                    <PositionTypeName code={hit.position_type_code} />
                  </td>
                  <td>
                    {territory && <TerritoryLink territory={territory} />}
                  </td>
                  <td>{body && <BodyLink body={body} />}</td>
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
        {hits.length === 0 && <EmptyState title="No similar positions." />}
      </Frame>
      {merge !== undefined && (
        <PositionMerge position={position} other={merge} closeHref={path} />
      )}
    </div>
  );
}

async function PositionMerge({
  position,
  other,
  closeHref,
}: {
  position: PositionDetail;
  other: number;
  closeHref: string;
}) {
  const loaded = await loadPosition(String(other));
  if ('refused' in loaded || loaded.item.id === position.id) return null;
  const [kept, gone] = [position, loaded.item].sort((a, b) => a.id - b.id);
  const [facts, labels, keptHolders, goneHolders] = await Promise.all([
    listComparedFacts('position', kept.facts, gone.facts),
    labelsFor({
      territories: [
        kept.territory_id,
        gone.territory_id,
        kept.receiving_territory_id,
        gone.receiving_territory_id,
      ],
      bodies: [kept.body_id, gone.body_id],
    }),
    countAll('/tenures', { position: kept.id }),
    countAll('/tenures', { position: gone.id }),
  ]);
  const one = (value: string | number | null) =>
    value === null ? [] : [String(value)];
  const territory = (id: number | null) =>
    one(id === null ? null : (labels.territories.get(id)?.label ?? null));
  const body = (p: PositionDetail) =>
    one(
      p.body_id === null ? null : (labels.bodies.get(p.body_id)?.label ?? null),
    );
  return (
    <MergeDialog
      noun="positions"
      kept={kept.id}
      gone={gone.id}
      action={mergePositionsAction}
      closeHref={closeHref}
    >
      <Compare sides={[kept, gone]}>
        <CompareRow
          label="Type"
          values={[one(kept.position_type_code), one(gone.position_type_code)]}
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
        <CompareRow label="Body" values={[body(kept), body(gone)]} />
        <CompareRow label="Status" values={[[kept.status], [gone.status]]} />
        <CompareRow
          label="Expected size"
          values={[one(kept.expected_size), one(gone.expected_size)]}
        />
        <CompareRow
          label="Holders"
          unmarked
          values={[[formatNumber(keptHolders)], [formatNumber(goneHolders)]]}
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
        The records of {gone.label} move to {kept.label}, and their facts and
        tenures follow. Its type, territory, accreditation, body and size are
        kept where set, and filled from the other where not.
      </p>
    </MergeDialog>
  );
}

import { Metadata } from 'next';
import Link from 'next/link';
import { redirect } from 'next/navigation';

import {
  deletePositionAction,
  setPositionReceivingAction,
} from '@/app/(admin)/admin/positions/[id]/actions';
import BodyLink from '@/components/admin/BodyLink';
import DeleteButton from '@/components/admin/DeleteButton';
import DetailTabs from '@/components/admin/DetailTabs';
import { Field, Fields } from '@/components/admin/Fields';
import Missing from '@/components/admin/Missing';
import Num from '@/components/admin/Num';
import PartialDate from '@/components/admin/PartialDate';
import Picked from '@/components/admin/Picked';
import PositionBodyEdit from '@/components/admin/PositionBodyEdit';
import PositionTerritoryEdit from '@/components/admin/PositionTerritoryEdit';
import PositionTypeEdit from '@/components/admin/PositionTypeEdit';
import PositionTypeName from '@/components/admin/PositionTypeName';
import ReceivingTerritoryEdit from '@/components/admin/ReceivingTerritoryEdit';
import Refused from '@/components/admin/Refused';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import Toolbar from '@/components/admin/Toolbar';
import { POSITIONS_PATH, positionHref } from '@/lib/admin/paths';
import { getMe } from '@/lib/cadre/accounts';
import { formatRef } from '@/lib/cadre/format';
import { countAll } from '@/lib/cadre/client';
import { getPositionExposure } from '@/lib/cadre/exposure';
import { getBody, getTerritory, listPositionTypes } from '@/lib/cadre/labels';
import { loadPositionPages } from '@/lib/cadre/positionPages';
import { loadPosition, positionsHref } from '@/lib/cadre/positions';
import { canEditData, isAdmin } from '@/lib/cadre/roles';

type Props = React.PropsWithChildren<{ params: Promise<{ id: string }> }>;

const PARENT = { href: POSITIONS_PATH, label: 'Positions' };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const loaded = await loadPosition((await params).id);
  return { title: 'refused' in loaded ? 'Position' : loaded.item.label };
}

export default async function PositionLayout({ params, children }: Props) {
  const { id } = await params;
  const loaded = await loadPosition(id);
  if ('refused' in loaded) {
    return (
      <Refused title="Position" parent={PARENT}>
        {loaded.refused}
      </Refused>
    );
  }
  const position = loaded.item;
  // cadre answers a merged-away id with the survivor; show it at its own address.
  if (String(position.id) !== id) redirect(positionHref(position.id));

  const me = await getMe();
  const [territory, receiving, body, types, holders, pages, exposure, history] =
    await Promise.all([
      getTerritory(position.territory_id),
      position.receiving_territory_id === null
        ? null
        : getTerritory(position.receiving_territory_id),
      position.body_id === null ? null : getBody(position.body_id),
      listPositionTypes(),
      countAll('/tenures', { position: position.id }),
      loadPositionPages(position.id),
      getPositionExposure(position.id),
      isAdmin(me) ? countAll(`/positions/${position.id}/history`) : null,
    ]);
  const editable = canEditData(me);
  const typeCode = position.position_type_code;
  const facts = Object.values(position.facts).flat().length;
  const base = positionHref(position.id);

  return (
    <>
      <Toolbar
        title={position.label}
        parent={PARENT}
        meta={formatRef(position.id)}
      >
        <span className="small text-body-secondary">
          changed <Stamp at={position.changed_at} />
        </span>
        {editable && (
          <DeleteButton
            noun="position"
            id={position.id}
            action={deletePositionAction}
          />
        )}
      </Toolbar>
      <div className="p-4">
        <Fields>
          <Field
            label="Type"
            sub={types.find((t) => t.code === typeCode)?.label}
          >
            <span className="d-inline-flex align-items-center gap-1">
              {typeCode === null ? (
                <Link href={positionsHref({ aligned: 'false' })}>
                  <PositionTypeName code={null} />
                </Link>
              ) : (
                <Link href={positionsHref({ type: [typeCode] })}>
                  <PositionTypeName code={typeCode} />
                </Link>
              )}
              {editable && (
                <PositionTypeEdit
                  positionId={position.id}
                  current={typeCode}
                  types={types.map(({ code, label }) => ({ code, label }))}
                />
              )}
            </span>
          </Field>
          <Field label="Territory" sub={territory.level}>
            <span className="d-inline-flex align-items-center gap-1">
              <TerritoryLink territory={territory} />
              {editable && (
                <PositionTerritoryEdit
                  positionId={position.id}
                  current={territory.id}
                />
              )}
            </span>
          </Field>
          <Field label="Receiving territory">
            <span className="d-inline-flex align-items-center gap-1">
              {receiving ? (
                <TerritoryLink territory={receiving} />
              ) : (
                <Missing>none</Missing>
              )}
              {editable && (
                <ReceivingTerritoryEdit
                  id={position.id}
                  current={position.receiving_territory_id}
                  action={setPositionReceivingAction}
                />
              )}
            </span>
          </Field>
          <Field label="Body">
            <span className="d-inline-flex align-items-center gap-1">
              {body ? <BodyLink body={body} /> : <Missing>none</Missing>}
              {editable && (
                <PositionBodyEdit
                  positionId={position.id}
                  current={position.body_id}
                />
              )}
            </span>
          </Field>
          <Field label="Status">
            <StatusText status={position.status} />
          </Field>
          <Field label="Dissolved">
            <PartialDate value={position.dissolution_date} missing="no date" />
            <Picked from="Picked from the dissolutionDate facts: the latest of the most precise values" />
          </Field>
          <Field label="Expected size">
            <Num value={position.expected_size} />
          </Field>
          <Field label="Created">
            <Stamp at={position.created_at} />
          </Field>
        </Fields>
      </div>
      <DetailTabs
        tabs={[
          { label: 'Facts', href: base, count: facts },
          { label: 'Holders', href: `${base}holders/`, count: holders },
          {
            label: 'Pages',
            href: `${base}pages/`,
            count: 'item' in pages ? pages.item.length : undefined,
          },
          {
            label: 'Exposure',
            href: `${base}exposure/`,
            count: exposure.regimes.length,
          },
          { label: 'Similar', href: `${base}similar/` },
          {
            label: 'Records',
            href: `${base}records/`,
            count: position.records.length,
          },
          ...(history === null
            ? []
            : [{ label: 'History', href: `${base}history/`, count: history }]),
        ]}
      />
      <div className="pt-3 px-4 pb-4">{children}</div>
    </>
  );
}

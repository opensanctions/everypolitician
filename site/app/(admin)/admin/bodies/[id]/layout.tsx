import { Metadata } from 'next';
import Link from 'next/link';
import { redirect } from 'next/navigation';

import {
  deleteBodyAction,
  setBodyReceivingAction,
} from '@/app/(admin)/admin/bodies/[id]/actions';
import BodyLink from '@/components/admin/BodyLink';
import BodyParentEdit from '@/components/admin/BodyParentEdit';
import BodyTerritoryEdit from '@/components/admin/BodyTerritoryEdit';
import BodyTypeEdit from '@/components/admin/BodyTypeEdit';
import BodyTypeName from '@/components/admin/BodyTypeName';
import DeleteButton from '@/components/admin/DeleteButton';
import DetailTabs from '@/components/admin/DetailTabs';
import { Field, Fields } from '@/components/admin/Fields';
import Missing from '@/components/admin/Missing';
import Num from '@/components/admin/Num';
import PartialDate from '@/components/admin/PartialDate';
import Picked from '@/components/admin/Picked';
import ReceivingTerritoryEdit from '@/components/admin/ReceivingTerritoryEdit';
import Refused from '@/components/admin/Refused';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import Toolbar from '@/components/admin/Toolbar';
import { BODIES_PATH, bodyHref } from '@/lib/admin/paths';
import { getMe } from '@/lib/cadre/accounts';
import { bodiesHref, loadBody } from '@/lib/cadre/bodies';
import { countAll } from '@/lib/cadre/client';
import { formatRef } from '@/lib/cadre/format';
import { getBody, getTerritory, listBodyTypes } from '@/lib/cadre/labels';
import { canEditData, isAdmin } from '@/lib/cadre/roles';
import { loadTerms } from '@/lib/cadre/terms';

type Props = React.PropsWithChildren<{ params: Promise<{ id: string }> }>;

const PARENT = { href: BODIES_PATH, label: 'Bodies' };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const loaded = await loadBody((await params).id);
  return { title: 'refused' in loaded ? 'Body' : loaded.item.label };
}

export default async function BodyLayout({ params, children }: Props) {
  const { id } = await params;
  const loaded = await loadBody(id);
  if ('refused' in loaded) {
    return (
      <Refused title="Body" parent={PARENT}>
        {loaded.refused}
      </Refused>
    );
  }
  const body = loaded.item;
  // cadre answers a merged-away id with the survivor; show it at its own address.
  if (String(body.id) !== id) redirect(bodyHref(body.id));

  const me = await getMe();
  const [territory, receiving, parent, types, positions, terms, history] =
    await Promise.all([
      getTerritory(body.territory_id),
      body.receiving_territory_id === null
        ? null
        : getTerritory(body.receiving_territory_id),
      body.parent_id === null ? null : getBody(body.parent_id),
      listBodyTypes(),
      countAll('/positions', { body: body.id }),
      loadTerms(body.id),
      isAdmin(me) ? countAll(`/bodies/${body.id}/history`) : null,
    ]);
  const editable = canEditData(me);
  const typeCode = body.body_type_code;
  const facts = Object.values(body.facts).flat().length;
  const base = bodyHref(body.id);

  return (
    <>
      <Toolbar title={body.label} parent={PARENT} meta={formatRef(body.id)}>
        <span className="small text-body-secondary">
          changed <Stamp at={body.changed_at} />
        </span>
        {editable && (
          <DeleteButton noun="body" id={body.id} action={deleteBodyAction} />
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
                <BodyTypeName code={null} />
              ) : (
                <Link href={bodiesHref({ type: [typeCode] })}>
                  <BodyTypeName code={typeCode} />
                </Link>
              )}
              {editable && (
                <BodyTypeEdit
                  bodyId={body.id}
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
                <BodyTerritoryEdit bodyId={body.id} current={territory.id} />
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
                  id={body.id}
                  current={body.receiving_territory_id}
                  action={setBodyReceivingAction}
                />
              )}
            </span>
          </Field>
          <Field label="Part of">
            <span className="d-inline-flex align-items-center gap-1">
              {parent ? (
                <BodyLink body={parent} />
              ) : (
                <Missing>top level</Missing>
              )}
              {editable && (
                <BodyParentEdit bodyId={body.id} current={body.parent_id} />
              )}
            </span>
          </Field>
          <Field label="Status">
            <StatusText status={body.status} />
          </Field>
          <Field label="Dissolved">
            <PartialDate value={body.dissolution_date} missing="no date" />
            <Picked from="Picked from the dissolutionDate facts: the latest of the most precise values" />
          </Field>
          <Field label="Expected size">
            <Num value={body.expected_size} />
          </Field>
          <Field label="Created">
            <Stamp at={body.created_at} />
          </Field>
        </Fields>
      </div>
      <DetailTabs
        tabs={[
          { label: 'Facts', href: base, count: facts },
          { label: 'Positions', href: `${base}positions/`, count: positions },
          {
            label: 'Terms',
            href: `${base}terms/`,
            count: 'item' in terms ? terms.item.length : undefined,
          },
          { label: 'Similar', href: `${base}similar/` },
          {
            label: 'Records',
            href: `${base}records/`,
            count: body.records.length,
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

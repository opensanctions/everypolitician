import { Metadata } from 'next';
import { redirect } from 'next/navigation';

import { deleteTerritoryAction } from '@/app/(admin)/admin/territories/[id]/actions';
import Code from '@/components/admin/Code';
import DeleteButton from '@/components/admin/DeleteButton';
import DetailTabs from '@/components/admin/DetailTabs';
import { Field, Fields } from '@/components/admin/Fields';
import Missing from '@/components/admin/Missing';
import Num from '@/components/admin/Num';
import PartialDate from '@/components/admin/PartialDate';
import Refused from '@/components/admin/Refused';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryAttributesEdit from '@/components/admin/TerritoryAttributesEdit';
import TerritoryLink from '@/components/admin/TerritoryLink';
import TerritoryParentEdit from '@/components/admin/TerritoryParentEdit';
import Toolbar from '@/components/admin/Toolbar';
import { TERRITORIES_PATH, territoryHref } from '@/lib/admin/paths';
import { getMe } from '@/lib/cadre/accounts';
import { formatRef } from '@/lib/cadre/format';
import { countAll } from '@/lib/cadre/client';
import { getTerritory } from '@/lib/cadre/labels';
import { canEditPolicy, isAdmin } from '@/lib/cadre/roles';
import { loadTerritory } from '@/lib/cadre/territories';

type Props = React.PropsWithChildren<{ params: Promise<{ id: string }> }>;

const PARENT = { href: TERRITORIES_PATH, label: 'Territories' };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const loaded = await loadTerritory((await params).id);
  return { title: 'refused' in loaded ? 'Territory' : loaded.item.label };
}

export default async function TerritoryLayout({ params, children }: Props) {
  const { id } = await params;
  const loaded = await loadTerritory(id);
  if ('refused' in loaded) {
    return (
      <Refused title="Territory" parent={PARENT}>
        {loaded.refused}
      </Refused>
    );
  }
  const territory = loaded.item;
  // cadre answers a merged-away id with the survivor; show it at its own address.
  if (String(territory.id) !== id) redirect(territoryHref(territory.id));

  const me = await getMe();
  const [parent, childCount, positions, people, bodies, history] =
    await Promise.all([
      territory.parent_id === null ? null : getTerritory(territory.parent_id),
      countAll('/territories', { parent: territory.id }),
      countAll('/positions', { territory: territory.id }),
      countAll('/persons', { territory: territory.id }),
      countAll('/bodies', { territory: territory.id }),
      isAdmin(me) ? countAll(`/territories/${territory.id}/history`) : null,
    ]);
  const editable = canEditPolicy(me);
  const attributes = (focus: 'code' | 'level' | 'status') =>
    editable && (
      <TerritoryAttributesEdit
        territory={{
          id: territory.id,
          code: territory.code,
          level: territory.level,
          status: territory.status,
        }}
        focus={focus}
      />
    );
  const facts = Object.values(territory.facts).flat().length;
  const base = territoryHref(territory.id);

  return (
    <>
      <Toolbar
        title={territory.label}
        parent={PARENT}
        meta={formatRef(territory.id)}
      >
        <span className="small text-body-secondary">
          changed <Stamp at={territory.changed_at} />
        </span>
        {editable && (
          <DeleteButton
            noun="territory"
            id={territory.id}
            action={deleteTerritoryAction}
          />
        )}
      </Toolbar>
      <div className="p-4">
        <Fields>
          <Field label="Code">
            <span className="d-inline-flex align-items-center gap-1">
              {territory.code ? (
                <Code>{territory.code}</Code>
              ) : (
                <Missing>none</Missing>
              )}
              {attributes('code')}
            </span>
          </Field>
          <Field
            label="Level"
            sub={territory.is_country ? 'country' : undefined}
          >
            <span className="d-inline-flex align-items-center gap-1">
              <Code>{territory.level}</Code>
              {attributes('level')}
            </span>
          </Field>
          <Field label="Parent">
            <span className="d-inline-flex align-items-center gap-1">
              {parent ? (
                <TerritoryLink territory={parent} />
              ) : (
                <Missing>top level</Missing>
              )}
              {editable && (
                <TerritoryParentEdit
                  territoryId={territory.id}
                  current={territory.parent_id}
                />
              )}
            </span>
          </Field>
          <Field label="Population">
            <Num value={territory.population} />
          </Field>
          <Field label="Status">
            <span className="d-inline-flex align-items-center gap-1">
              <StatusText status={territory.status} />
              {attributes('status')}
            </span>
          </Field>
          <Field label="Dissolved">
            <PartialDate value={territory.dissolution_date} missing="no date" />
          </Field>
          <Field label="Created">
            <Stamp at={territory.created_at} />
          </Field>
        </Fields>
      </div>
      <DetailTabs
        tabs={[
          { label: 'Facts', href: base, count: facts },
          { label: 'Children', href: `${base}children/`, count: childCount },
          { label: 'Positions', href: `${base}positions/`, count: positions },
          { label: 'People', href: `${base}people/`, count: people },
          { label: 'Bodies', href: `${base}bodies/`, count: bodies },
          { label: 'Similar', href: `${base}similar/` },
          {
            label: 'Records',
            href: `${base}records/`,
            count: territory.records.length,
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

import { Metadata } from 'next';
import Link from 'next/link';
import { redirect } from 'next/navigation';

import DetailTabs from '@/components/admin/DetailTabs';
import { Field, Fields } from '@/components/admin/Fields';
import Missing from '@/components/admin/Missing';
import Notice from '@/components/admin/Notice';
import Num from '@/components/admin/Num';
import PositionTerritoryEdit from '@/components/admin/PositionTerritoryEdit';
import PositionTypeEdit from '@/components/admin/PositionTypeEdit';
import PositionTypeName from '@/components/admin/PositionTypeName';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import Toolbar from '@/components/admin/Toolbar';
import { POSITIONS_PATH, positionHref } from '@/lib/admin/paths';
import { getMe } from '@/lib/cadre/accounts';
import { countAll } from '@/lib/cadre/client';
import {
  getBody,
  getTerritory,
  listPositionTypes,
  positionTypeLabels,
} from '@/lib/cadre/labels';
import {
  loadPosition,
  positionsHref,
  parsePositionsView,
  type PositionsView,
} from '@/lib/cadre/positions';
import { canEditData, isAdmin } from '@/lib/cadre/roles';
import styles from '@/styles/admin/DetailPage.module.scss';

type Props = React.PropsWithChildren<{ params: Promise<{ id: string }> }>;

const PARENT = { href: POSITIONS_PATH, label: 'Positions' };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const loaded = await loadPosition((await params).id);
  return { title: 'item' in loaded ? loaded.item.label : 'Position' };
}

export default async function PositionLayout({ params, children }: Props) {
  const { id } = await params;
  const loaded = await loadPosition(id);
  if ('refused' in loaded) {
    return (
      <>
        <Toolbar title="Position" parent={PARENT} />
        <Notice>{loaded.refused}</Notice>
      </>
    );
  }
  const position = loaded.item;
  // cadre answers a merged-away id with the survivor; show it at its own address.
  if (String(position.id) !== id) redirect(positionHref(position.id));

  const me = await getMe();
  const [territory, body, typeLabels, types, history] = await Promise.all([
    getTerritory(position.territory_id),
    position.body_id === null ? null : getBody(position.body_id),
    positionTypeLabels(),
    listPositionTypes(),
    isAdmin(me) ? countAll(`/positions/${position.id}/history`) : null,
  ]);
  const editable = canEditData(me);
  const listed = (change: Partial<PositionsView>) =>
    positionsHref({ ...parsePositionsView({}), ...change });
  const typeCode = position.position_type_code;
  const facts = Object.values(position.facts).flat().length;
  const base = positionHref(position.id);

  return (
    <>
      <Toolbar
        title={position.label}
        parent={PARENT}
        meta={`ep/${position.id}`}
      >
        <span className={styles.changed}>
          changed <Stamp at={position.changed_at} />
        </span>
      </Toolbar>
      <div className={styles.header}>
        <Fields>
          <Field
            label="Type"
            sub={typeCode === null ? undefined : typeLabels.get(typeCode)}
          >
            <span className={styles.editable}>
              {typeCode === null ? (
                <Link href={listed({ aligned: 'false' })}>
                  <PositionTypeName code={null} />
                </Link>
              ) : (
                <Link href={listed({ type: [typeCode] })}>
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
            <span className={styles.editable}>
              <TerritoryLink territory={territory} />
              {editable && (
                <PositionTerritoryEdit
                  positionId={position.id}
                  current={{
                    id: territory.id,
                    code: territory.code,
                    label: territory.label,
                    level: territory.level,
                    status: territory.status,
                  }}
                />
              )}
            </span>
          </Field>
          <Field label="Body">
            {body ? (
              <Link href={listed({ body: [body.id] })}>{body.label}</Link>
            ) : (
              <Missing>none</Missing>
            )}
          </Field>
          <Field label="Status">
            <StatusText status={position.status} />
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
      <div className={styles.body}>{children}</div>
    </>
  );
}

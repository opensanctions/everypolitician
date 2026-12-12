import { Metadata } from 'next';
import Link from 'next/link';
import { redirect } from 'next/navigation';

import DetailTabs from '@/components/admin/DetailTabs';
import { Field, Fields } from '@/components/admin/Fields';
import PositionTerritoryEdit from '@/components/admin/PositionTerritoryEdit';
import PositionTypeEdit from '@/components/admin/PositionTypeEdit';
import PositionTypeName from '@/components/admin/PositionTypeName';
import TerritoryName from '@/components/admin/TerritoryName';
import Toolbar from '@/components/admin/Toolbar';
import { getMe } from '@/lib/cadre/accounts';
import { formatStamp } from '@/lib/cadre/format';
import {
  getBody,
  getTerritory,
  listPositionTypes,
  positionTypeLabels,
} from '@/lib/cadre/labels';
import {
  POSITIONS_PATH,
  loadPosition,
  positionsHref,
  parsePositionsView,
  type PositionsView,
} from '@/lib/cadre/positions';
import { canEditData } from '@/lib/cadre/roles';
import { TERRITORIES_PATH } from '@/lib/cadre/territories';
import styles from '@/styles/admin/DetailPage.module.scss';

type Props = React.PropsWithChildren<{ params: Promise<{ id: string }> }>;

const PARENT = { href: POSITIONS_PATH, label: 'Positions' };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const loaded = await loadPosition((await params).id);
  return { title: 'position' in loaded ? loaded.position.label : 'Position' };
}

export default async function PositionLayout({ params, children }: Props) {
  const { id } = await params;
  const loaded = await loadPosition(id);
  if ('refused' in loaded) {
    return (
      <>
        <Toolbar title="Position" parent={PARENT} />
        <p className={styles.notice}>{loaded.refused}</p>
      </>
    );
  }
  const { position } = loaded;
  // cadre answers a merged-away id with the survivor; show it at its own address.
  if (String(position.id) !== id) redirect(`${POSITIONS_PATH}${position.id}/`);

  const [territory, body, typeLabels, types, me] = await Promise.all([
    getTerritory(position.territory_id),
    position.body_id === null ? null : getBody(position.body_id),
    positionTypeLabels(),
    listPositionTypes(),
    getMe(),
  ]);
  const editable = canEditData(me);
  const listed = (change: Partial<PositionsView>) =>
    positionsHref({ ...parsePositionsView({}), ...change });
  const typeCode = position.position_type_code;
  const facts = Object.values(position.facts).flat().length;
  const base = `${POSITIONS_PATH}${position.id}/`;

  return (
    <>
      <Toolbar
        title={position.label}
        parent={PARENT}
        meta={`ep/${position.id}`}
      >
        <span className={styles.changed}>
          changed {formatStamp(position.changed_at)}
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
              <Link href={`${TERRITORIES_PATH}${territory.id}/`}>
                <TerritoryName territory={territory} />
              </Link>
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
              <span className={styles.none}>none</span>
            )}
          </Field>
          <Field label="Status">{position.status}</Field>
          <Field label="Expected size">
            {position.expected_size ?? (
              <span className={styles.none}>unknown</span>
            )}
          </Field>
          <Field label="Created">
            <span className={styles.stamp}>
              {formatStamp(position.created_at)}
            </span>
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
        ]}
      />
      <div className={styles.body}>{children}</div>
    </>
  );
}

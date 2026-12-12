import { Metadata } from 'next';
import Link from 'next/link';
import { redirect } from 'next/navigation';

import DetailTabs from '@/components/admin/DetailTabs';
import { Field, Fields } from '@/components/admin/Fields';
import TerritoryName from '@/components/admin/TerritoryName';
import Toolbar from '@/components/admin/Toolbar';
import { getMe } from '@/lib/cadre/accounts';
import { countOf } from '@/lib/cadre/client';
import { formatStamp } from '@/lib/cadre/format';
import { getTerritory } from '@/lib/cadre/labels';
import { ADMIN } from '@/lib/cadre/roles';
import { TERRITORIES_PATH, loadTerritory } from '@/lib/cadre/territories';
import styles from '@/styles/admin/DetailPage.module.scss';

type Props = React.PropsWithChildren<{ params: Promise<{ id: string }> }>;

const PARENT = { href: TERRITORIES_PATH, label: 'Territories' };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const loaded = await loadTerritory((await params).id);
  return {
    title: 'territory' in loaded ? loaded.territory.label : 'Territory',
  };
}

export default async function TerritoryLayout({ params, children }: Props) {
  const { id } = await params;
  const loaded = await loadTerritory(id);
  if ('refused' in loaded) {
    return (
      <>
        <Toolbar title="Territory" parent={PARENT} />
        <p className={styles.notice}>{loaded.refused}</p>
      </>
    );
  }
  const { territory } = loaded;
  // cadre answers a merged-away id with the survivor; show it at its own address.
  if (String(territory.id) !== id) {
    redirect(`${TERRITORIES_PATH}${territory.id}/`);
  }

  const me = await getMe();
  const admin = me.roles.includes(ADMIN);
  const [parent, children_, positions, bodies, history] = await Promise.all([
    territory.parent_id === null ? null : getTerritory(territory.parent_id),
    countOf('/territories', { parent: territory.id }),
    countOf('/positions', { territory: territory.id }),
    countOf('/bodies', { territory: territory.id }),
    admin ? countOf(`/territories/${territory.id}/history`) : null,
  ]);
  const facts = Object.values(territory.facts).flat().length;
  const base = `${TERRITORIES_PATH}${territory.id}/`;

  return (
    <>
      <Toolbar
        title={territory.label}
        parent={PARENT}
        meta={`ep/${territory.id}`}
      >
        <span className={styles.changed}>
          changed {formatStamp(territory.changed_at)}
        </span>
      </Toolbar>
      <div className={styles.header}>
        <Fields>
          <Field label="Code">
            {territory.code ? (
              <span className={styles.stamp}>{territory.code}</span>
            ) : (
              <span className={styles.none}>none</span>
            )}
          </Field>
          <Field
            label="Level"
            sub={territory.is_country ? 'country' : undefined}
          >
            <span className={styles.stamp}>{territory.level}</span>
          </Field>
          <Field label="Parent">
            {parent ? (
              <Link href={`${TERRITORIES_PATH}${parent.id}/`}>
                <TerritoryName territory={parent} />
              </Link>
            ) : (
              <span className={styles.none}>top level</span>
            )}
          </Field>
          <Field label="Population">
            {territory.population?.toLocaleString('en') ?? (
              <span className={styles.none}>unknown</span>
            )}
          </Field>
          <Field label="Status">{territory.status}</Field>
          <Field label="Created">
            <span className={styles.stamp}>
              {formatStamp(territory.created_at)}
            </span>
          </Field>
        </Fields>
      </div>
      <DetailTabs
        tabs={[
          { label: 'Facts', href: base, count: facts },
          { label: 'Children', href: `${base}children/`, count: children_ },
          { label: 'Positions', href: `${base}positions/`, count: positions },
          { label: 'Bodies', href: `${base}bodies/`, count: bodies },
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
      <div className={styles.body}>{children}</div>
    </>
  );
}

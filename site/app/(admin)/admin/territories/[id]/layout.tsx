import { Metadata } from 'next';
import { redirect } from 'next/navigation';

import Code from '@/components/admin/Code';
import DetailTabs from '@/components/admin/DetailTabs';
import { Field, Fields } from '@/components/admin/Fields';
import Missing from '@/components/admin/Missing';
import Notice from '@/components/admin/Notice';
import Num from '@/components/admin/Num';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import Toolbar from '@/components/admin/Toolbar';
import { TERRITORIES_PATH, territoryHref } from '@/lib/admin/paths';
import { getMe } from '@/lib/cadre/accounts';
import { countAll } from '@/lib/cadre/client';
import { getTerritory } from '@/lib/cadre/labels';
import { isAdmin } from '@/lib/cadre/roles';
import { loadTerritory } from '@/lib/cadre/territories';
import styles from '@/styles/admin/DetailPage.module.scss';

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
      <>
        <Toolbar title="Territory" parent={PARENT} />
        <Notice>{loaded.refused}</Notice>
      </>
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
  const facts = Object.values(territory.facts).flat().length;
  const base = territoryHref(territory.id);

  return (
    <>
      <Toolbar
        title={territory.label}
        parent={PARENT}
        meta={`ep/${territory.id}`}
      >
        <span className={styles.changed}>
          changed <Stamp at={territory.changed_at} />
        </span>
      </Toolbar>
      <div className={styles.header}>
        <Fields>
          <Field label="Code">
            {territory.code ? (
              <Code>{territory.code}</Code>
            ) : (
              <Missing>none</Missing>
            )}
          </Field>
          <Field
            label="Level"
            sub={territory.is_country ? 'country' : undefined}
          >
            <Code>{territory.level}</Code>
          </Field>
          <Field label="Parent">
            {parent ? (
              <TerritoryLink territory={parent} />
            ) : (
              <Missing>top level</Missing>
            )}
          </Field>
          <Field label="Population">
            <Num value={territory.population} />
          </Field>
          <Field label="Status">
            <StatusText status={territory.status} />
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

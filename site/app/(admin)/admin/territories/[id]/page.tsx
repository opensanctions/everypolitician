import FactsAdd from '@/components/admin/FactsAdd';
import FactsTable from '@/components/admin/FactsTable';
import { getMe, listAccountNames } from '@/lib/cadre/accounts';
import {
  listLanguages,
  listProperties,
  loadFactValues,
} from '@/lib/cadre/facts';
import { loadTerritory } from '@/lib/cadre/territories';
import { canEditPolicy } from '@/lib/cadre/roles';
import styles from '@/styles/admin/DetailPage.module.scss';

type Props = { params: Promise<{ id: string }> };

export default async function TerritoryFactsPage({ params }: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  const { item } = loaded;
  const [me, authors, values] = await Promise.all([
    getMe(),
    listAccountNames(),
    loadFactValues('territory', item.facts),
  ]);
  if (!canEditPolicy(me)) {
    return <FactsTable facts={item.facts} authors={authors} values={values} />;
  }
  const [properties, languages] = await Promise.all([
    listProperties('territory'),
    listLanguages(),
  ]);
  return (
    <div className={styles.tab}>
      <div className={styles.strip}>
        <FactsAdd
          resource="territory"
          subject={item.label}
          records={item.records}
          properties={properties}
          languages={languages}
        />
      </div>
      <FactsTable
        facts={item.facts}
        authors={authors}
        values={values}
        edit={{ resource: 'territory', me: me.id }}
      />
    </div>
  );
}

import FactsAdd from '@/components/admin/FactsAdd';
import FactsTable from '@/components/admin/FactsTable';
import { getMe, listAccountNames } from '@/lib/cadre/accounts';
import { listLanguages, listProperties } from '@/lib/cadre/facts';
import { loadPosition } from '@/lib/cadre/positions';
import { canEditData } from '@/lib/cadre/roles';
import styles from '@/styles/admin/DetailPage.module.scss';

type Props = { params: Promise<{ id: string }> };

export default async function PositionFactsPage({ params }: Props) {
  const loaded = await loadPosition((await params).id);
  if ('refused' in loaded) return null;
  const { item } = loaded;
  const [me, authors] = await Promise.all([getMe(), listAccountNames()]);
  if (!canEditData(me))
    return <FactsTable facts={item.facts} authors={authors} />;
  const [properties, languages] = await Promise.all([
    listProperties('position'),
    listLanguages(),
  ]);
  return (
    <div className={styles.tab}>
      <div className={styles.strip}>
        <FactsAdd
          resource="position"
          subject={item.label}
          records={item.records}
          properties={properties}
          languages={languages}
        />
      </div>
      <FactsTable
        facts={item.facts}
        authors={authors}
        edit={{ resource: 'position', me: me.id }}
      />
    </div>
  );
}

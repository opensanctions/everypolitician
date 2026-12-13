import FactsAdd from '@/components/admin/FactsAdd';
import FactsTable from '@/components/admin/FactsTable';
import { getMe, listAccountNames } from '@/lib/cadre/accounts';
import { listLanguages, listProperties } from '@/lib/cadre/facts';
import { loadPerson } from '@/lib/cadre/persons';
import { canEditData, isAdmin } from '@/lib/cadre/roles';
import styles from '@/styles/admin/DetailPage.module.scss';

type Props = { params: Promise<{ id: string }> };

export default async function PersonFactsPage({ params }: Props) {
  const loaded = await loadPerson((await params).id);
  if ('refused' in loaded) return null;
  const { item } = loaded;
  const [me, authors] = await Promise.all([getMe(), listAccountNames()]);
  // A restricted person's facts are withheld from all but admin, and a suppressed
  // person takes no writes at all.
  const withheld = item.status === 'restricted' && !isAdmin(me);
  const suppressed = item.status === 'suppressed';
  if (!canEditData(me) || withheld || suppressed) {
    return <FactsTable facts={item.facts} authors={authors} />;
  }
  const [properties, languages] = await Promise.all([
    listProperties('person'),
    listLanguages(),
  ]);
  return (
    <div className={styles.tab}>
      <div className={styles.strip}>
        <FactsAdd
          resource="person"
          subject={item.label ?? `Person #${item.id}`}
          records={item.records}
          properties={properties}
          languages={languages}
        />
      </div>
      <FactsTable
        facts={item.facts}
        authors={authors}
        edit={
          // cadre keeps a restricted person's facts: none may be retired.
          item.status === 'restricted'
            ? undefined
            : { resource: 'person', me: me.id }
        }
      />
    </div>
  );
}

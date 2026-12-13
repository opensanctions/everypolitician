import FactsTab from '@/components/admin/FactsTab';
import { getMe } from '@/lib/cadre/accounts';
import { loadPerson } from '@/lib/cadre/persons';
import { canEditData, isAdmin } from '@/lib/cadre/roles';

type Props = { params: Promise<{ id: string }> };

export default async function PersonFactsPage({ params }: Props) {
  const loaded = await loadPerson((await params).id);
  if ('refused' in loaded) return null;
  const { item } = loaded;
  const me = await getMe();
  // A restricted person's facts are withheld from all but admin, who may add but
  // not retire them; a suppressed person takes no writes at all.
  const restricted = item.status === 'restricted';
  const editable =
    canEditData(me) &&
    (!restricted || isAdmin(me)) &&
    item.status !== 'suppressed';
  return (
    <FactsTab
      resource="person"
      facts={item.facts}
      records={item.records}
      subject={item.label ?? `Person #${item.id}`}
      editable={editable}
      retirable={editable && !restricted}
    />
  );
}

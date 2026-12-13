import FactsTab from '@/components/admin/FactsTab';
import { getMe } from '@/lib/cadre/accounts';
import { loadBody } from '@/lib/cadre/bodies';
import { canEditData } from '@/lib/cadre/roles';

type Props = { params: Promise<{ id: string }> };

export default async function BodyFactsPage({ params }: Props) {
  const loaded = await loadBody((await params).id);
  if ('refused' in loaded) return null;
  const { item } = loaded;
  return (
    <FactsTab
      resource="body"
      facts={item.facts}
      records={item.records}
      subject={item.label}
      editable={canEditData(await getMe())}
    />
  );
}

import FactsTab from '@/components/admin/FactsTab';
import { getMe } from '@/lib/cadre/accounts';
import { canEditPolicy } from '@/lib/cadre/roles';
import { loadTerritory } from '@/lib/cadre/territories';

type Props = { params: Promise<{ id: string }> };

export default async function TerritoryFactsPage({ params }: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  const { item } = loaded;
  return (
    <FactsTab
      resource="territory"
      facts={item.facts}
      records={item.records}
      subject={item.label}
      editable={canEditPolicy(await getMe())}
    />
  );
}

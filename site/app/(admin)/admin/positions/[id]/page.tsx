import FactsTab from '@/components/admin/FactsTab';
import { getMe } from '@/lib/cadre/accounts';
import { loadPosition } from '@/lib/cadre/positions';
import { canEditData } from '@/lib/cadre/roles';

type Props = { params: Promise<{ id: string }> };

export default async function PositionFactsPage({ params }: Props) {
  const loaded = await loadPosition((await params).id);
  if ('refused' in loaded) return null;
  const { item } = loaded;
  return (
    <FactsTab
      resource="position"
      facts={item.facts}
      records={item.records}
      subject={item.label}
      editable={canEditData(await getMe())}
    />
  );
}

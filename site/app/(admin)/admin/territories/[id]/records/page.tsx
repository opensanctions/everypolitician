import RecordsTable from '@/components/admin/RecordsTable';
import { loadTerritory } from '@/lib/cadre/territories';

type Props = { params: Promise<{ id: string }> };

export default async function TerritoryRecordsPage({ params }: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  return (
    <RecordsTable records={loaded.territory.records} apiPath="/territories" />
  );
}

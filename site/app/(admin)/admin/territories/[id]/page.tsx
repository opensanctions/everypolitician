import FactsTable from '@/components/admin/FactsTable';
import { loadTerritory } from '@/lib/cadre/territories';

type Props = { params: Promise<{ id: string }> };

export default async function TerritoryFactsPage({ params }: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  return <FactsTable facts={loaded.territory.facts} />;
}

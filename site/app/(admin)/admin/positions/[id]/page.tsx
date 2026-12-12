import FactsTable from '@/components/admin/FactsTable';
import { loadPosition } from '@/lib/cadre/positions';

type Props = { params: Promise<{ id: string }> };

export default async function PositionFactsPage({ params }: Props) {
  const loaded = await loadPosition((await params).id);
  if ('refused' in loaded) return null;
  return <FactsTable facts={loaded.position.facts} />;
}

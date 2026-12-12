import FactsTable from '@/components/admin/FactsTable';
import { loadPerson } from '@/lib/cadre/persons';

type Props = { params: Promise<{ id: string }> };

export default async function PersonFactsPage({ params }: Props) {
  const loaded = await loadPerson((await params).id);
  if ('refused' in loaded) return null;
  return <FactsTable facts={loaded.item.facts} />;
}

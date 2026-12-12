import RecordsTable from '@/components/admin/RecordsTable';
import { loadPerson } from '@/lib/cadre/persons';

type Props = { params: Promise<{ id: string }> };

export default async function PersonRecordsPage({ params }: Props) {
  const loaded = await loadPerson((await params).id);
  if ('refused' in loaded) return null;
  return <RecordsTable records={loaded.item.records} apiPath="/persons" />;
}

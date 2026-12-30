import RecordsTable from '@/components/admin/RecordsTable';
import { loadBody } from '@/lib/cadre/bodies';

type Props = { params: Promise<{ id: string }> };

export default async function BodyRecordsPage({ params }: Props) {
  const loaded = await loadBody((await params).id);
  if ('refused' in loaded) return null;
  return <RecordsTable records={loaded.item.records} apiPath="/bodies" />;
}

import RecordsTable from '@/components/admin/RecordsTable';
import { loadPosition } from '@/lib/cadre/positions';

type Props = { params: Promise<{ id: string }> };

export default async function PositionRecordsPage({ params }: Props) {
  const loaded = await loadPosition((await params).id);
  if ('refused' in loaded) return null;
  return (
    <RecordsTable records={loaded.position.records} apiPath="/positions" />
  );
}

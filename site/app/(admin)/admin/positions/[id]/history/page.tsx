import HistoryTab from '@/components/admin/HistoryTab';
import { positionHref } from '@/lib/admin/paths';
import { offset, type SearchValue } from '@/lib/admin/view';
import { loadPosition } from '@/lib/cadre/positions';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function PositionHistoryPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadPosition((await params).id);
  if ('refused' in loaded) return null;
  const { id } = loaded.item;
  return (
    <HistoryTab
      collection="/positions"
      id={id}
      path={`${positionHref(id)}history/`}
      offset={offset((await searchParams).offset)}
    />
  );
}

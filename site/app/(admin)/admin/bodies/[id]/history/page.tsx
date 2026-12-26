import HistoryTab from '@/components/admin/HistoryTab';
import { bodyHref } from '@/lib/admin/paths';
import { offset, type SearchValue } from '@/lib/admin/view';
import { loadBody } from '@/lib/cadre/bodies';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function BodyHistoryPage({ params, searchParams }: Props) {
  const loaded = await loadBody((await params).id);
  if ('refused' in loaded) return null;
  const { id } = loaded.item;
  return (
    <HistoryTab
      collection="/bodies"
      id={id}
      path={`${bodyHref(id)}history/`}
      offset={offset((await searchParams).offset)}
    />
  );
}

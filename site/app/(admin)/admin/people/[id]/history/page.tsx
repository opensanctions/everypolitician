import HistoryTab from '@/components/admin/HistoryTab';
import { personHref } from '@/lib/admin/paths';
import { offset, type SearchValue } from '@/lib/admin/view';
import { loadPerson } from '@/lib/cadre/persons';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function PersonHistoryPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadPerson((await params).id);
  if ('refused' in loaded) return null;
  const { id } = loaded.item;
  return (
    <HistoryTab
      collection="/persons"
      id={id}
      path={`${personHref(id)}history/`}
      offset={offset((await searchParams).offset)}
    />
  );
}

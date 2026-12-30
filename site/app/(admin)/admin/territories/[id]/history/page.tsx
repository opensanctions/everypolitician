import HistoryTab from '@/components/admin/HistoryTab';
import { territoryHref } from '@/lib/admin/paths';
import { offset, type SearchValue } from '@/lib/admin/view';
import { loadTerritory } from '@/lib/cadre/territories';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function TerritoryHistoryPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  const { id } = loaded.item;
  return (
    <HistoryTab
      collection="/territories"
      id={id}
      path={`${territoryHref(id)}history/`}
      offset={offset((await searchParams).offset)}
    />
  );
}

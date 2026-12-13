import Id from '@/components/admin/Id';

/** Name the account that wrote something, or show its id when its name is unknown. */
export default function AccountName({
  id,
  name,
}: {
  id: number;
  name: string | undefined;
}) {
  if (name === undefined) return <Id id={id} />;
  return <span title={`#${id}`}>{name}</span>;
}

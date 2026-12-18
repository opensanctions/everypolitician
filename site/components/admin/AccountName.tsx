import Hint from '@/components/admin/Hint';
import Id from '@/components/admin/Id';

/**
 * Name the account that wrote something, or show its id when its name is unknown.
 *
 * A name is an identifier, such as a job's slug, so it never wraps.
 */
export default function AccountName({
  id,
  name,
}: {
  id: number;
  name: string | undefined;
}) {
  if (name === undefined) return <Id id={id} />;
  return (
    <Hint text={`#${id}`}>
      <span className="text-nowrap">{name}</span>
    </Hint>
  );
}

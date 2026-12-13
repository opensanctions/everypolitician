import Id from '@/components/admin/Id';
import styles from '@/styles/admin/AccountName.module.scss';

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
    <span className={styles.name} title={`#${id}`}>
      {name}
    </span>
  );
}

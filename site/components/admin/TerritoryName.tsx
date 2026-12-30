import type { TerritoryDetail } from '@/lib/cadre/types';
import styles from '@/styles/admin/TerritoryName.module.scss';

/** Name a territory as admin rows do: its code, when it has one, before its label. */
export default function TerritoryName({
  territory,
}: {
  territory: Pick<TerritoryDetail, 'code' | 'label'>;
}) {
  return (
    <span className={styles.name}>
      {territory.code && <span className={styles.code}>{territory.code}</span>}
      {territory.label}
    </span>
  );
}

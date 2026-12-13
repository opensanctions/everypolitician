import Code from '@/components/admin/Code';
import Missing from '@/components/admin/Missing';
import { formatRef } from '@/lib/cadre/format';
import styles from '@/styles/admin/Compare.module.scss';

/** Two resources side by side: a caption and id for each, the one that stays first. */
export type Sides = [
  { id: number; label: string | null },
  { id: number; label: string | null },
];

/** How a row's two sides relate: the same, a single value each that differs, or neither. */
export type Mark = 'same' | 'conflict' | undefined;

/**
 * Say how two sides of a comparison relate.
 *
 * Sides that hold the same values are the same; a single value on each side that
 * differs is a conflict, such as two dates of birth. Lists that differ, such as
 * names, are expected to and stay unmarked, as does a side with nothing.
 */
export function markOf(kept: string[], gone: string[]): Mark {
  if (kept.length === 0 || gone.length === 0) return undefined;
  const a = new Set(kept);
  const b = new Set(gone);
  if (a.size === b.size && [...a].every((value) => b.has(value))) return 'same';
  if (a.size === 1 && b.size === 1) return 'conflict';
  return undefined;
}

/**
 * Compare two resources before a merge, row by row, the one that keeps its id first.
 *
 * Rows that agree are marked, and so are single values that disagree, so a reviewer
 * sees at a glance what the merge joins and what it leaves for picking to decide.
 */
export function Compare({
  sides,
  children,
}: React.PropsWithChildren<{ sides: Sides }>) {
  const [kept, gone] = sides;
  return (
    <div className={styles.compare}>
      <div className={`${styles.head} ${styles.key}`} />
      <div className={styles.head}>
        <div className={styles.caption}>{kept.label}</div>
        <div className="small text-body-tertiary">
          <Code>{formatRef(kept.id)}</Code> keeps this id
        </div>
      </div>
      <div className={styles.head}>
        <div className={styles.caption}>{gone.label}</div>
        <div className="small text-body-tertiary">
          <Code>{formatRef(gone.id)}</Code> becomes a redirect
        </div>
      </div>
      {children}
    </div>
  );
}

/**
 * Show one row of a comparison: the values each side holds, marked by how they relate.
 *
 * `code` shows the values as identifiers, such as records or dates. `unmarked`
 * leaves a row whose values never agree or conflict, such as a count of holders.
 */
export function CompareRow({
  label,
  values: [kept, gone],
  code = false,
  unmarked = false,
}: {
  label: string;
  values: [string[], string[]];
  code?: boolean;
  unmarked?: boolean;
}) {
  const mark = unmarked ? undefined : markOf(kept, gone);
  const className = mark && styles[mark];
  const side = (values: string[]) =>
    values.length === 0 ? (
      <Missing>none</Missing>
    ) : code ? (
      values.map((value, i) => (
        <span key={value}>
          {i > 0 && ', '}
          <Code>{value}</Code>
        </span>
      ))
    ) : (
      values.join(', ')
    );
  return (
    <>
      <div className={styles.key}>{label}</div>
      <div className={className}>{side(kept)}</div>
      <div className={className}>{side(gone)}</div>
    </>
  );
}

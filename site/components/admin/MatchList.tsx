import Link from 'next/link';

import Code from '@/components/admin/Code';
import styles from '@/styles/admin/PickList.module.scss';

/** One resource a search found, as a link to its page. */
export type MatchOption = {
  key: string;
  href: string;
  code?: string | null;
  label: React.ReactNode;
  detail?: React.ReactNode;
  muted?: boolean;
};

/**
 * List what cadre already holds under a name, each linked to its page.
 *
 * Shown while a new resource is named, so that whoever creates it opens the one
 * that exists instead of making it twice. Rows look like a picker's.
 */
export default function MatchList({ matches }: { matches: MatchOption[] }) {
  return (
    <div className={styles.options}>
      {matches.map((match) => (
        <Link
          key={match.key}
          href={match.href}
          className={[styles.option, match.muted && 'text-body-tertiary']
            .filter(Boolean)
            .join(' ')}
        >
          <Code>{match.code}</Code>
          <span>{match.label}</span>
          <span className="small text-body-secondary">{match.detail}</span>
        </Link>
      ))}
    </div>
  );
}

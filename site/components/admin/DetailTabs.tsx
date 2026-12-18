'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Badge } from 'react-bootstrap';

import { formatNumber } from '@/lib/cadre/format';
import styles from '@/styles/admin/DetailTabs.module.scss';

/** One tab of a detail view: a route of its own under the resource's path. */
export type DetailTab = { label: string; href: string; count?: number };

/**
 * Switch between the sections of one resource's detail view.
 *
 * Each tab is its own route, so it loads and pages its own data and can be linked;
 * the tab whose path is the current one is marked selected.
 */
export default function DetailTabs({ tabs }: { tabs: DetailTab[] }) {
  const pathname = usePathname().replace(/\/$/, '');
  return (
    <nav className={styles.tabs} aria-label="Sections">
      {tabs.map((tab) => {
        const current = tab.href.replace(/\/$/, '') === pathname;
        return (
          <Link
            key={tab.href}
            href={tab.href}
            className={styles.tab}
            aria-current={current ? 'page' : undefined}
          >
            {tab.label}
            {tab.count !== undefined && (
              <Badge bg="body-secondary" className="font-monospace">
                {formatNumber(tab.count)}
              </Badge>
            )}
          </Link>
        );
      })}
    </nav>
  );
}

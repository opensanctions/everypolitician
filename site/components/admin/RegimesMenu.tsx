'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  Dropdown,
  DropdownItem,
  DropdownMenu,
  DropdownToggle,
} from 'react-bootstrap';

import { REGIMES_PATH, regimeHref } from '@/lib/admin/paths';
import type { Regime } from '@/lib/cadre/types';
import navStyles from '@/styles/admin/NavLink.module.scss';
import menu from '@/styles/admin/Menu.module.scss';
import styles from '@/styles/admin/RegimesMenu.module.scss';

/** Open any regime from the app bar, marked current on the regime pages. */
export default function RegimesMenu({ regimes }: { regimes: Regime[] }) {
  const pathname = usePathname();
  const current = pathname.startsWith(REGIMES_PATH)
    ? decodeURIComponent(pathname.slice(REGIMES_PATH.length).replace(/\/$/, ''))
    : null;
  return (
    <Dropdown>
      <DropdownToggle
        as="button"
        type="button"
        className={`${navStyles.link} ${styles.toggle}`}
        aria-current={current !== null ? 'page' : undefined}
      >
        Regimes
      </DropdownToggle>
      <DropdownMenu className={menu.menu}>
        {regimes.map((regime) => (
          <DropdownItem
            key={regime.code}
            as={Link}
            href={regimeHref(regime.code)}
            active={regime.code === current}
            className={menu.item}
          >
            <span className={menu.code}>{regime.code}</span>
            <span className={menu.label}>{regime.label}</span>
          </DropdownItem>
        ))}
      </DropdownMenu>
    </Dropdown>
  );
}

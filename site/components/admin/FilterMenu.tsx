'use client';

import Link from 'next/link';
import {
  Dropdown,
  DropdownItem,
  DropdownMenu,
  DropdownToggle,
} from 'react-bootstrap';
import { Plus } from 'react-bootstrap-icons';

import styles from '@/styles/admin/FilterMenu.module.scss';
import menu from '@/styles/admin/Menu.module.scss';

/** One choice in a filter menu: the list as it is with that choice made. */
export type FilterOption = {
  label: string;
  code?: string;
  href: string;
  current: boolean;
};

/**
 * Offer the values of one filter from a chip in a list's filter row.
 *
 * Each option is a link to the list with that value set, so the choice lands in the
 * URL like every other filter.
 */
export default function FilterMenu({
  label,
  options,
}: {
  label: string;
  options: FilterOption[];
}) {
  return (
    <Dropdown>
      <DropdownToggle as="button" type="button" className={styles.chip}>
        <Plus aria-hidden="true" />
        {label}
      </DropdownToggle>
      <DropdownMenu className={menu.menu}>
        {options.map((option) => (
          <DropdownItem
            key={option.href}
            as={Link}
            href={option.href}
            active={option.current}
            className={menu.item}
          >
            {option.code && <span className={menu.code}>{option.code}</span>}
            <span className={menu.label}>{option.label}</span>
          </DropdownItem>
        ))}
      </DropdownMenu>
    </Dropdown>
  );
}

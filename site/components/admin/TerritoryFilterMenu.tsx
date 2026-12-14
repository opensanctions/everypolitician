'use client';

import Link from 'next/link';
import { useId } from 'react';
import {
  Dropdown,
  DropdownItem,
  DropdownItemText,
  DropdownMenu,
  DropdownToggle,
} from 'react-bootstrap';
import { Plus } from 'react-bootstrap-icons';

import { searchTerritoriesAction } from '@/app/(admin)/admin/territories/actions';
import SearchInput from '@/components/admin/SearchInput';
import { searchEmpty, useSearch } from '@/components/admin/useSearch';
import { viewHref, type ViewParams } from '@/lib/admin/view';
import styles from '@/styles/admin/FilterMenu.module.scss';
import menu from '@/styles/admin/Menu.module.scss';

/**
 * Offer a list's territory filter from a chip that searches territories.
 *
 * Territories are too many for a `FilterMenu`, so the menu starts with a search box
 * and lists what it finds. Each hit links to the list at `path` with that territory
 * set as `name` beside the view's other filters, `params`, starting again at the
 * first page.
 */
export default function TerritoryFilterMenu({
  label = 'Territory',
  name = 'territory',
  path,
  params,
}: {
  label?: string;
  name?: string;
  path: string;
  params: ViewParams;
}) {
  const search = useSearch(searchTerritoriesAction);
  const inputId = useId();
  return (
    <Dropdown
      autoClose="outside"
      onToggle={(show) => {
        if (show) {
          requestAnimationFrame(() =>
            document.getElementById(inputId)?.focus(),
          );
        }
      }}
    >
      <DropdownToggle as="button" type="button" className={styles.chip}>
        <Plus aria-hidden="true" />
        {label}
      </DropdownToggle>
      <DropdownMenu className={menu.menu}>
        <div className="px-2 pb-2">
          <SearchInput
            id={inputId}
            label="Search territories"
            placeholder="Name, code or record key"
            value={search.query}
            onChange={search.setQuery}
          />
        </div>
        {search.hits.length === 0 && (
          <DropdownItemText className="small text-body-secondary">
            {searchEmpty(search, 'a name, code or record key', 'territory')}
          </DropdownItemText>
        )}
        {search.hits.map((t) => (
          <DropdownItem
            key={t.id}
            as={Link}
            href={viewHref(path, { ...params, [name]: [t.id] })}
            className={[
              menu.item,
              t.status !== 'active' && 'text-body-tertiary',
            ]
              .filter(Boolean)
              .join(' ')}
          >
            <span className={menu.code}>{t.code}</span>
            <span className={menu.label}>{t.label}</span>
            <span className="small text-body-secondary">{t.level}</span>
          </DropdownItem>
        ))}
      </DropdownMenu>
    </Dropdown>
  );
}

'use client';

import { useId, useState } from 'react';
import { FormControl } from 'react-bootstrap';

import Code from '@/components/admin/Code';
import styles from '@/styles/admin/Combobox.module.scss';

/** A value a combobox suggests, with the muted detail that tells it apart. */
export type ComboOption = { value: string; detail: string };

/**
 * Return the options a query suggests: values it prefixes first, then those with
 * a detail word it prefixes, each in the order given.
 */
export function matchOptions(
  options: ComboOption[],
  query: string,
): ComboOption[] {
  const q = query.trim().toLowerCase();
  if (!q) return options;
  const byValue = options.filter((o) => o.value.toLowerCase().startsWith(q));
  const byDetail = options.filter(
    (o) =>
      !byValue.includes(o) &&
      o.detail
        .toLowerCase()
        .split(/[^\p{L}\p{N}]+/u)
        .some((word) => word.startsWith(q)),
  );
  return [...byValue, ...byDetail];
}

/**
 * Type a code from a known list, with suggestions as you type.
 *
 * Use it where cadre accepts only listed codes, such as a fact's property or lang,
 * but people know the codes well enough to type them. The field submits what is
 * typed, so a code off the list still reaches cadre to be refused there.
 */
export default function Combobox({
  name,
  label,
  options,
  placeholder,
  showDetail = false,
  autoFocus,
}: {
  name: string;
  label: string;
  options: ComboOption[];
  placeholder?: string;
  /** Show the detail of a typed code inside the field, where it is wide enough. */
  showDetail?: boolean;
  autoFocus?: boolean;
}) {
  const [value, setValue] = useState('');
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  const matches = matchOptions(options, value);
  const exact = options.find((o) => o.value === value);
  const shown = open && matches.length > 0;

  const pick = (option: ComboOption) => {
    setValue(option.value);
    setOpen(false);
  };
  const move = (by: number) => {
    const next = shown ? (active + by + matches.length) % matches.length : 0;
    setOpen(true);
    setActive(next);
    document
      .getElementById(`${listId}-${next}`)
      ?.scrollIntoView?.({ block: 'nearest' });
  };

  return (
    <div className={styles.combobox}>
      <FormControl
        name={name}
        role="combobox"
        aria-label={label}
        aria-autocomplete="list"
        aria-expanded={shown}
        aria-controls={listId}
        aria-activedescendant={shown ? `${listId}-${active}` : undefined}
        placeholder={placeholder}
        autoFocus={autoFocus}
        autoComplete="off"
        spellCheck={false}
        className="font-monospace"
        value={value}
        onChange={(e) => {
          setValue(e.target.value);
          setActive(0);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            move(e.key === 'ArrowDown' ? 1 : -1);
          } else if (e.key === 'Enter' && shown) {
            e.preventDefault();
            pick(matches[active]);
          } else if (e.key === 'Escape' && shown) {
            // Close the list, not the dialog around it.
            e.stopPropagation();
            setOpen(false);
          }
        }}
      />
      {showDetail && exact && !shown && (
        <span className={styles.hint} aria-hidden="true">
          {exact.detail}
        </span>
      )}
      {shown && (
        <ul
          id={listId}
          role="listbox"
          aria-label={label}
          className={styles.list}
        >
          {matches.map((option, i) => (
            <li
              key={option.value}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? styles.active : undefined}
              // Picking on mousedown keeps the field's focus, so blur does not close first.
              onMouseDown={(e) => {
                e.preventDefault();
                pick(option);
              }}
              onMouseEnter={() => setActive(i)}
            >
              <Code>{option.value}</Code>
              <span className={styles.detail}>{option.detail}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

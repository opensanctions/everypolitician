'use client';

import { useRef, useState, useTransition } from 'react';
import {
  Alert,
  Button,
  FormControl,
  Modal,
  ModalBody,
  ModalFooter,
  ModalHeader,
  ModalTitle,
} from 'react-bootstrap';
import { Search } from 'react-bootstrap-icons';

import type { ActionResult } from '@/lib/admin/actions';
import styles from '@/styles/admin/PickDialog.module.scss';

/** One row of a picker: a mono code column, the label, and a muted detail. */
export type PickOption = {
  key: string;
  code?: string | null;
  label: React.ReactNode;
  detail?: React.ReactNode;
  muted?: boolean;
};

/**
 * Pick one value for a field from a searchable list, and write it.
 *
 * The caller owns the search: it filters or fetches `options` for `query`. The
 * current value starts picked; the write runs `onPick` and closes on success, or
 * shows cadre's refusal in the dialog. `clear` names a button that writes null.
 */
export default function PickDialog({
  title,
  searchLabel,
  query,
  onQuery,
  options,
  current,
  empty,
  submit,
  clear,
  onPick,
  onClose,
}: {
  title: string;
  searchLabel: string;
  query: string;
  onQuery: (query: string) => void;
  options: PickOption[];
  current: string | null;
  empty: string;
  submit: string;
  clear?: string;
  onPick: (key: string | null) => Promise<ActionResult>;
  onClose: () => void;
}) {
  const [picked, setPicked] = useState(current);
  const [refusal, setRefusal] = useState<string>();
  const [pending, startTransition] = useTransition();
  const search = useRef<HTMLInputElement>(null);

  const write = (key: string | null) =>
    startTransition(async () => {
      const result = await onPick(key);
      if (result?.ok) onClose();
      else if (result) setRefusal(result.detail);
    });

  return (
    <Modal
      show
      size="lg"
      onHide={onClose}
      // The modal takes focus as it opens; hand it to the search once it is shown.
      onEntered={() => search.current?.focus()}
      aria-labelledby="pick-dialog-title"
    >
      <ModalHeader closeButton>
        <ModalTitle id="pick-dialog-title" className={styles.title}>
          {title}
        </ModalTitle>
      </ModalHeader>
      <ModalBody className={styles.body}>
        <div className={styles.search}>
          <Search className={styles.icon} aria-hidden="true" />
          <FormControl
            type="search"
            className={styles.input}
            ref={search}
            aria-label={searchLabel}
            value={query}
            onChange={(e) => onQuery(e.target.value)}
          />
        </div>
        {options.length === 0 ? (
          <p className={styles.empty}>{empty}</p>
        ) : (
          <div className={styles.options}>
            {options.map((option) => (
              <button
                key={option.key}
                type="button"
                className={[
                  styles.option,
                  option.key === picked && styles.picked,
                  option.muted && styles.muted,
                ]
                  .filter(Boolean)
                  .join(' ')}
                aria-pressed={option.key === picked}
                onClick={() => setPicked(option.key)}
              >
                <span className={styles.code}>{option.code}</span>
                <span>
                  {option.label}
                  {option.key === current && (
                    <span className={styles.detail}> · current</span>
                  )}
                </span>
                <span className={styles.detail}>{option.detail}</span>
              </button>
            ))}
          </div>
        )}
        {refusal && (
          <Alert variant="danger" className={styles.refusal}>
            {refusal}
          </Alert>
        )}
      </ModalBody>
      <ModalFooter className={styles.footer}>
        {clear && current !== null && (
          <Button variant="link" disabled={pending} onClick={() => write(null)}>
            {clear}
          </Button>
        )}
        <span className={styles.spacer} />
        <Button variant="outline-secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button
          variant="primary"
          disabled={pending || picked === null || picked === current}
          onClick={() => write(picked)}
        >
          {submit}
        </Button>
      </ModalFooter>
    </Modal>
  );
}

'use client';

import { Button } from 'react-bootstrap';
import { PencilFill } from 'react-bootstrap-icons';

import styles from '@/styles/admin/EditButton.module.scss';

/** Open a header field's edit dialog from a small pencil beside its value. */
export default function EditButton({
  label,
  onClick,
}: {
  label: string;
  onClick: () => void;
}) {
  return (
    <Button
      variant="link"
      size="sm"
      className={styles.edit}
      aria-label={label}
      title={label}
      onClick={onClick}
    >
      <PencilFill aria-hidden />
    </Button>
  );
}

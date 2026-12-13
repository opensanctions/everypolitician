import { Button } from 'react-bootstrap';
import { PencilFill } from 'react-bootstrap-icons';

import Hint from '@/components/admin/Hint';

/** Open a header field's edit dialog from a small pencil beside its value. */
export default function EditButton({
  label,
  onClick,
}: {
  label: string;
  onClick: () => void;
}) {
  return (
    <Hint text={label}>
      <Button
        variant="link"
        size="sm"
        className="py-0 px-1 lh-1 text-body-secondary"
        aria-label={label}
        onClick={onClick}
      >
        <PencilFill aria-hidden />
      </Button>
    </Hint>
  );
}

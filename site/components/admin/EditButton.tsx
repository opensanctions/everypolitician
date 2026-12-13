import { Button } from 'react-bootstrap';
import { PencilFill } from 'react-bootstrap-icons';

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
      className="py-0 px-1 lh-1 text-body-secondary"
      aria-label={label}
      title={label}
      onClick={onClick}
    >
      <PencilFill aria-hidden />
    </Button>
  );
}

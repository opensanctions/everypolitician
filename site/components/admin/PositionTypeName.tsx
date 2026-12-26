import Code from '@/components/admin/Code';
import Missing from '@/components/admin/Missing';

/** Name a position's type by its code, with its label on hover, or say it has none. */
export default function PositionTypeName({
  code,
  label,
}: {
  code: string | null;
  label?: string;
}) {
  if (code === null) return <Missing>not aligned</Missing>;
  return <Code title={label}>{code}</Code>;
}

import Code from '@/components/admin/Code';
import Missing from '@/components/admin/Missing';

/**
 * Show one of cadre's dates, which are as precise as their source: a year, a month
 * or a day.
 *
 * A null date is absent and says so with `missing`, "unknown" by default.
 */
export default function PartialDate({
  value,
  missing = 'unknown',
}: {
  value: string | null;
  missing?: string;
}) {
  return value === null ? <Missing>{missing}</Missing> : <Code>{value}</Code>;
}

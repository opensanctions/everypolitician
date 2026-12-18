import Code from '@/components/admin/Code';
import { formatRecord } from '@/lib/cadre/format';
import type { RecordRef as Ref } from '@/lib/cadre/types';

/** Show a record as `namespace/key`, where it stands for a resource cadre did not resolve or fetch. */
export default function RecordRef({ record }: { record: Ref }) {
  return <Code>{formatRecord(record)}</Code>;
}

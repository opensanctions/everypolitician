import FactsAdd from '@/components/admin/FactsAdd';
import FactsTable from '@/components/admin/FactsTable';
import { getMe, listAccountNames } from '@/lib/cadre/accounts';
import {
  listLanguages,
  listProperties,
  loadFactValues,
  type FactResource,
} from '@/lib/cadre/facts';
import type { FactsRead, RecordRef } from '@/lib/cadre/types';

/**
 * Show a resource's facts tab: its facts, and for an editor the way to add more.
 *
 * `editable` is the page's call, by role and the resource's state; `retirable`
 * says whether existing facts may also be retired or deprecated, which is all of
 * them unless the resource keeps its facts, such as a restricted person.
 */
export default async function FactsTab({
  resource,
  facts,
  records,
  subject,
  editable,
  retirable = editable,
}: {
  resource: FactResource;
  facts: FactsRead;
  records: RecordRef[];
  subject: string;
  editable: boolean;
  retirable?: boolean;
}) {
  const [me, authors, values] = await Promise.all([
    getMe(),
    listAccountNames(),
    loadFactValues(resource, facts),
  ]);
  const edit = retirable ? { resource, me: me.id } : undefined;
  if (!editable) {
    return (
      <FactsTable facts={facts} authors={authors} values={values} edit={edit} />
    );
  }
  const [properties, languages] = await Promise.all([
    listProperties(resource),
    listLanguages(),
  ]);
  return (
    <div className="d-flex flex-column gap-2">
      <div className="d-flex justify-content-end small">
        <FactsAdd
          resource={resource}
          subject={subject}
          records={records}
          properties={properties}
          languages={languages}
        />
      </div>
      <FactsTable facts={facts} authors={authors} values={values} edit={edit} />
    </div>
  );
}

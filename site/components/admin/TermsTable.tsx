import DataTable from '@/components/admin/DataTable';
import ExternalLink from '@/components/admin/ExternalLink';
import Missing from '@/components/admin/Missing';
import PartialDate from '@/components/admin/PartialDate';
import TermDelete from '@/components/admin/TermDelete';
import { formatHost } from '@/lib/cadre/format';
import type { Term } from '@/lib/cadre/types';

/** Show one page of a body's legislative calendar, newest term first. */
export default function TermsTable({
  terms,
  editable,
}: {
  terms: Term[];
  editable: boolean;
}) {
  return (
    <DataTable>
      <thead>
        <tr>
          <th>Label</th>
          <th>Start</th>
          <th>End</th>
          <th>Source</th>
          {editable && (
            <th>
              <span className="visually-hidden">Actions</span>
            </th>
          )}
        </tr>
      </thead>
      <tbody>
        {terms.map((term) => (
          <tr key={term.id}>
            <td>{term.label || <Missing>none</Missing>}</td>
            <td>
              <PartialDate value={term.start_date} />
            </td>
            <td>
              <PartialDate value={term.end_date} />
            </td>
            <td>
              {term.source_url ? (
                <ExternalLink href={term.source_url}>
                  {formatHost(term.source_url)}
                </ExternalLink>
              ) : (
                <Missing>none</Missing>
              )}
            </td>
            {editable && (
              <td className="text-end">
                <TermDelete term={term} />
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </DataTable>
  );
}

import DataTable from '@/components/admin/DataTable';
import ExternalLink from '@/components/admin/ExternalLink';
import Missing from '@/components/admin/Missing';
import PositionPageEdit from '@/components/admin/PositionPageEdit';
import PositionPageReject from '@/components/admin/PositionPageReject';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import type { PositionPage } from '@/lib/cadre/types';

/** Show one page of the URLs queued for reading a position's holders. */
export default function PositionPagesTable({
  pages,
  editable,
}: {
  pages: PositionPage[];
  editable: boolean;
}) {
  return (
    <DataTable>
      <thead>
        <tr>
          <th>URL</th>
          <th>Status</th>
          <th>Method</th>
          <th>Read</th>
          <th>Added</th>
          {editable && (
            <th>
              <span className="visually-hidden">Actions</span>
            </th>
          )}
        </tr>
      </thead>
      <tbody>
        {pages.map((page) => (
          <tr key={page.id}>
            <td>
              <ExternalLink href={page.url} />
            </td>
            <td>
              <StatusText status={page.status} />
            </td>
            <td>{page.method || <Missing>none</Missing>}</td>
            <td>
              {page.read_at ? (
                <Stamp at={page.read_at} />
              ) : (
                <Missing>never</Missing>
              )}
            </td>
            <td>
              <Stamp at={page.created_at} />
            </td>
            {editable && (
              <td className="text-end text-nowrap">
                <PositionPageEdit page={page} />
                {page.status !== 'rejected' && (
                  <PositionPageReject page={page} />
                )}
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </DataTable>
  );
}

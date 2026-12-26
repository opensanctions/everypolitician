import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import Notice from '@/components/admin/Notice';
import Pager from '@/components/admin/Pager';
import TermAdd from '@/components/admin/TermAdd';
import TermsTable from '@/components/admin/TermsTable';
import { bodyHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  offsetHref,
  type SearchValue,
} from '@/lib/admin/view';
import { getMe } from '@/lib/cadre/accounts';
import { loadBody } from '@/lib/cadre/bodies';
import { canEditData } from '@/lib/cadre/roles';
import { loadTerms } from '@/lib/cadre/terms';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function BodyTermsPage({ params, searchParams }: Props) {
  const loaded = await loadBody((await params).id);
  if ('refused' in loaded) return null;
  const body = loaded.item;
  const [calendar, me] = await Promise.all([loadTerms(body.id), getMe()]);
  if ('refused' in calendar) return <Notice>{calendar.refused}</Notice>;
  const terms = calendar.item;
  const editable = canEditData(me);
  // Deleting the only term on the last page takes the reader back one page.
  const last = Math.max(0, Math.ceil(terms.length / PAGE_SIZE) - 1);
  const offset = Math.min(
    readOffset((await searchParams).offset),
    last * PAGE_SIZE,
  );

  return (
    <div className="d-flex flex-column gap-2">
      {editable && (
        <div className="d-flex justify-content-end">
          <TermAdd bodyId={body.id} />
        </div>
      )}
      <Frame>
        <TermsTable
          terms={terms.slice(offset, offset + PAGE_SIZE)}
          editable={editable}
        />
        {terms.length === 0 && <EmptyState title="No terms recorded." />}
        <Pager
          offset={offset}
          limit={PAGE_SIZE}
          total={terms.length}
          hrefFor={offsetHref(`${bodyHref(body.id)}terms/`)}
        />
      </Frame>
    </div>
  );
}

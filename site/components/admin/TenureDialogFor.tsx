import TenureDialog from '@/components/admin/TenureDialog';
import { loadTenureView } from '@/lib/cadre/tenures';

/**
 * Open the tenure a list's URL names, over that list.
 *
 * A tenure cadre no longer holds, such as one just deleted, opens nothing.
 */
export default async function TenureDialogFor({
  id,
  closeHref,
}: {
  id: string;
  closeHref: string;
}) {
  const view = await loadTenureView(id);
  return view && <TenureDialog view={view} closeHref={closeHref} />;
}

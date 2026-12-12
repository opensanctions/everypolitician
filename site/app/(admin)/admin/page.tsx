import { redirect } from 'next/navigation';

import { POSITIONS_PATH } from '@/lib/admin/paths';

export default function AdminHome() {
  redirect(POSITIONS_PATH);
}

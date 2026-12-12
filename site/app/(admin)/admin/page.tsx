import { redirect } from 'next/navigation';

import { POSITIONS_PATH } from '@/lib/cadre/positions';

export default function AdminHome() {
  redirect(POSITIONS_PATH);
}

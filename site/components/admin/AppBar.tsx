import Image from 'next/image';
import Link from 'next/link';

import Hint from '@/components/admin/Hint';
import NavLink from '@/components/admin/NavLink';
import RegimesMenu from '@/components/admin/RegimesMenu';
import { canRead, isAdmin } from '@/lib/cadre/roles';
import type { Account, Regime } from '@/lib/cadre/types';
import styles from '@/styles/admin/AppBar.module.scss';

/** Render the 40px admin top bar: the mark, the sections the user may open, and who is signed in, linking to their account. */
export default function AppBar({
  me,
  regimes,
}: {
  me: Account | null;
  regimes: Regime[];
}) {
  return (
    <header className={styles.bar}>
      <Link href="/admin/" className={styles.brand}>
        <Image
          src="https://assets.opensanctions.org/images/ep/logo-icon-color.png"
          alt=""
          width={20}
          height={20}
        />
        EveryPolitician Cadre
      </Link>
      <nav className="d-flex align-items-center gap-1" aria-label="Main">
        {me && canRead(me) && (
          <>
            <NavLink href="/admin/people/">People</NavLink>
            <NavLink href="/admin/positions/">Positions</NavLink>
            <NavLink href="/admin/bodies/">Bodies</NavLink>
            <NavLink href="/admin/territories/">Territories</NavLink>
          </>
        )}
        {regimes.length > 0 && <RegimesMenu regimes={regimes} />}
        {me && isAdmin(me) && (
          <NavLink href="/admin/accounts/">Accounts</NavLink>
        )}
      </nav>
      <div className="ms-auto d-flex align-items-center gap-2">
        {me && (
          <Hint text={me.email ?? me.name}>
            <Link
              href="/admin/accounts/"
              className={styles.avatar}
              aria-label={`Signed in as ${me.name}`}
            >
              {me.name.charAt(0).toUpperCase()}
            </Link>
          </Hint>
        )}
      </div>
    </header>
  );
}

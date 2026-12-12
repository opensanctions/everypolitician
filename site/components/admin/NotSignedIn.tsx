import styles from '@/styles/admin/NotSignedIn.module.scss';

/** Say why admin cannot show anything when cadre does not know the caller. */
export default function NotSignedIn({ detail }: { detail: string }) {
  return (
    <div className={styles.empty}>
      <h1 className={styles.title}>Not signed in</h1>
      <p className="mb-0 text-muted">{detail}</p>
    </div>
  );
}

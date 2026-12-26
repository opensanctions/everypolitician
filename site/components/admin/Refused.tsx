import Notice from '@/components/admin/Notice';
import Toolbar from '@/components/admin/Toolbar';

/** Stand in for a view cadre refused: its toolbar, and the sentence saying why. */
export default function Refused({
  title,
  parent,
  children,
}: React.PropsWithChildren<{
  title: string;
  parent?: { href: string; label: string };
}>) {
  return (
    <>
      <Toolbar title={title} parent={parent} />
      <Notice>{children}</Notice>
    </>
  );
}

import Link from 'next/link';

/** Link a cell to the list narrowed to its value, reading as the value until hovered. */
export default function FilterLink({
  href,
  children,
}: React.PropsWithChildren<{ href: string }>) {
  return (
    <Link href={href} className="link-body-emphasis">
      {children}
    </Link>
  );
}

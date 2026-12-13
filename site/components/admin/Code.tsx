/**
 * Show an identifier: a code, key, level or email in the code font, never wrapping.
 *
 * `title` names what the code stands for, shown on hover.
 */
export default function Code({
  title,
  children,
}: React.PropsWithChildren<{ title?: string }>) {
  return (
    <span className="font-monospace" title={title}>
      {children}
    </span>
  );
}

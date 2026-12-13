import { formatUrl } from '@/lib/cadre/format';

/**
 * Link to a page outside the admin, opening it in a new tab.
 *
 * For source URLs and URL-typed facts. The full URL shows on hover; the text is the
 * URL without its scheme unless `children` says it more briefly, such as its host.
 */
export default function ExternalLink({
  href,
  className,
  children,
}: React.PropsWithChildren<{ href: string; className?: string }>) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      title={href}
      className={className}
    >
      {children ?? formatUrl(href)}
    </a>
  );
}

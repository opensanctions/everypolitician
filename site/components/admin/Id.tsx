/** Refer to a resource or account by its id, as `#12`, where no name can be shown. */
export default function Id({ id }: { id: number }) {
  return <span className="font-monospace text-body-tertiary">#{id}</span>;
}

/** Show a cadre timestamp to the minute, in UTC, as admin tables do. */
export function formatStamp(iso: string): string {
  return new Date(iso).toISOString().slice(0, 16).replace('T', ' ');
}

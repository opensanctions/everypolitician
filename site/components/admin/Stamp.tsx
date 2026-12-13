import { formatDay, formatStamp } from '@/lib/cadre/format';

/**
 * Show when something happened: the day, with the minute on hover.
 *
 * The day is what a table or header needs to tell rows apart; the minute is there
 * for the rare question of which write came first.
 */
export default function Stamp({ at }: { at: string }) {
  return (
    <time
      className="font-monospace text-body-secondary"
      dateTime={at}
      title={formatStamp(at)}
    >
      {formatDay(at)}
    </time>
  );
}

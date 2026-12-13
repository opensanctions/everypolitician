import Code from '@/components/admin/Code';
import EmptyState from '@/components/admin/EmptyState';
import ExposureLegend from '@/components/admin/ExposureLegend';
import Frame from '@/components/admin/Frame';
import Notice from '@/components/admin/Notice';
import PersonExposureTable from '@/components/admin/PersonExposureTable';
import { personHref } from '@/lib/admin/paths';
import { viewHref } from '@/lib/admin/view';
import { listAll } from '@/lib/cadre/client';
import {
  formatKept,
  getPersonExposure,
  personExposureRows,
} from '@/lib/cadre/exposure';
import { formatDiscard } from '@/lib/cadre/format';
import { labelsFor } from '@/lib/cadre/labels';
import { readOrRefuse } from '@/lib/cadre/load';
import { loadPerson } from '@/lib/cadre/persons';
import { listRules } from '@/lib/cadre/regimes';
import type { TenureRead } from '@/lib/cadre/types';

type Props = { params: Promise<{ id: string }> };

export default async function PersonExposurePage({ params }: Props) {
  const loaded = await loadPerson((await params).id);
  if ('refused' in loaded) return null;
  const person = loaded.item;
  const read = await readOrRefuse(() => getPersonExposure(person.id), {
    403: "A restricted person's exposure is read only by admin.",
  });
  if ('refused' in read) return <Notice>{read.refused}</Notice>;
  const exposure = read.item;
  if (exposure.discarded) {
    return <Notice>{formatDiscard(exposure.discarded)}</Notice>;
  }
  const regimes = [
    ...new Set(exposure.tenures.flatMap((t) => t.windows.map((w) => w.regime))),
  ];
  if (regimes.length === 0) {
    return (
      <Frame>
        <EmptyState title="No regime applies.">
          No rule covers a position this person holds.
        </EmptyState>
      </Frame>
    );
  }
  const [tenures, rules, { positions }] = await Promise.all([
    listAll<TenureRead>('/tenures', { person: person.id }),
    listRules(regimes),
    labelsFor({ positions: exposure.tenures.map((t) => t.position.position) }),
  ]);
  const rows = personExposureRows(
    exposure,
    tenures,
    new Map(rules.map((rule) => [rule.code, rule])),
    (id) => positions.get(id)?.label ?? '',
  );
  const { kept, rule } = formatKept(exposure);
  const path = `${personHref(person.id)}tenures/`;

  return (
    <div className="d-flex flex-column gap-3">
      <div className="d-flex flex-wrap align-items-center justify-content-between gap-2">
        <span className="text-body-secondary">
          One row per regime and position. Each regime is judged on its own
          text.
        </span>
        <ExposureLegend states={['exposed', 'retained', 'lapsed']} />
      </div>
      <Frame>
        <PersonExposureTable
          rows={rows}
          positions={positions}
          tenureHref={(tenure) => viewHref(path, { tenure })}
        />
      </Frame>
      <p className="m-0 small">
        <span className="text-body-secondary">Data kept</span> {kept}
        {rule && (
          <span className="text-body-secondary">
            {' '}
            by <Code>{rule}</Code>, the longest period any rule names
          </span>
        )}
      </p>
    </div>
  );
}

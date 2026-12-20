import Code from '@/components/admin/Code';
import EmptyState from '@/components/admin/EmptyState';
import ExposureLegend from '@/components/admin/ExposureLegend';
import Frame from '@/components/admin/Frame';
import RuleExposureTable from '@/components/admin/RuleExposureTable';
import { getPositionExposure } from '@/lib/cadre/exposure';
import { formatSpan } from '@/lib/cadre/format';
import { getTerritory } from '@/lib/cadre/labels';
import { loadPosition } from '@/lib/cadre/positions';
import { listRules } from '@/lib/cadre/regimes';
import type { PositionDetail } from '@/lib/cadre/types';

type Props = { params: Promise<{ id: string }> };

function noRules(position: PositionDetail): string {
  if (position.status === 'historical')
    return 'A historical position has no rules.';
  if (position.position_type_code === null) {
    return 'Align it to a type to bring in the rules that cover it.';
  }
  return 'No rule covers this type at this territory.';
}

export default async function PositionExposurePage({ params }: Props) {
  const loaded = await loadPosition((await params).id);
  if ('refused' in loaded) return null;
  const position = loaded.item;
  const exposure = await getPositionExposure(position.id);
  if (exposure.rules.length === 0) {
    return (
      <Frame>
        <EmptyState title="No rules apply.">{noRules(position)}</EmptyState>
      </Frame>
    );
  }
  const [territory, read] = await Promise.all([
    getTerritory(position.territory_id),
    listRules(exposure.regimes),
  ]);
  const byCode = new Map(read.map((rule) => [rule.code, rule]));
  const rules = exposure.rules.flatMap((code) => byCode.get(code) ?? []);
  const retention = exposure.retention;

  return (
    <div className="d-flex flex-column gap-3">
      <div className="d-flex flex-wrap align-items-center justify-content-between gap-2">
        <span className="text-body-secondary">
          Rules that cover <Code>{position.position_type_code}</Code> in{' '}
          <Code>{territory.code}</Code>, {territory.level}. Each regime is
          judged on its own text.
        </span>
        <ExposureLegend states={['exposed', 'retained']} />
      </div>
      <Frame>
        <RuleExposureTable rules={rules} />
      </Frame>
      <p className="m-0 small">
        <span className="text-body-secondary">Data kept</span>{' '}
        {retention ? (
          <>
            {retention.days === null
              ? 'with no end'
              : `${formatSpan(retention.days)} after a tenure ends`}{' '}
            <span className="text-body-secondary">
              by <Code>{retention.rule}</Code>, the rule that holds a tenure
              longest
            </span>
          </>
        ) : (
          'not kept: no rule covers it'
        )}
      </p>
    </div>
  );
}

import { Metadata } from 'next';

import Notice from '@/components/admin/Notice';
import RegimeHeader from '@/components/admin/RegimeHeader';
import RulePanel from '@/components/admin/RulePanel';
import RuleToc from '@/components/admin/RuleToc';
import Toolbar from '@/components/admin/Toolbar';
import { CadreError } from '@/lib/cadre/errors';
import { sameTextAs } from '@/lib/cadre/format';
import { getTerritory } from '@/lib/cadre/labels';
import { getRegime, listLinkedTypes, listRules } from '@/lib/cadre/regimes';
import styles from '@/styles/admin/RegimePage.module.scss';

type Props = { params: Promise<{ code: string }> };

const REFUSALS: Record<number, (code: string) => string> = {
  403: () => 'Reading regimes needs data-viewer.',
  404: (code) => `No regime ${code}.`,
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { code } = await params;
  return { title: decodeURIComponent(code) };
}

async function load(code: string) {
  const [regime, rules, types] = await Promise.all([
    getRegime(code),
    listRules(code),
    listLinkedTypes(code),
  ]);
  const issuer = await getTerritory(regime.issuer_id);
  return { regime, rules, types, issuer };
}

export default async function RegimePage({ params }: Props) {
  const code = decodeURIComponent((await params).code);
  let data;
  try {
    data = await load(code);
  } catch (error) {
    const refusal = error instanceof CadreError && REFUSALS[error.status];
    if (!refusal) throw error;
    return (
      <>
        <Toolbar title="Regimes" />
        <Notice>{refusal(code)}</Notice>
      </>
    );
  }
  const { regime, rules, types, issuer } = data;
  const sameAs = sameTextAs(rules);
  const typeLabels = new Map(types.map((t) => [t.code, t.label]));
  return (
    <>
      <Toolbar title={regime.label} meta={regime.code} />
      <RegimeHeader regime={regime} issuer={issuer} rules={rules} />
      <div className="d-flex flex-column flex-lg-row align-items-lg-start">
        <RuleToc rules={rules} />
        <div className={`${styles.rules} d-flex flex-column gap-3 p-4`}>
          {rules.map((rule) => (
            <RulePanel
              key={rule.code}
              rule={rule}
              sameAs={sameAs.get(rule.code)}
              typeLabels={typeLabels}
            />
          ))}
        </div>
      </div>
    </>
  );
}

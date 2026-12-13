import Link from 'next/link';

import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import { ExposureMark } from '@/components/admin/ExposureState';
import { regimeHref } from '@/lib/admin/paths';
import { rulePhases } from '@/lib/cadre/exposure';
import type { RuleRead } from '@/lib/cadre/types';
import styles from '@/styles/admin/Exposure.module.scss';

/**
 * List the rules that cover a position, grouped by regime, with how long after
 * leaving office each requires and then permits PEP treatment.
 *
 * Pass the rules in the order to show; each regime's group starts where its code
 * first appears.
 */
export default function RuleExposureTable({ rules }: { rules: RuleRead[] }) {
  return (
    <DataTable kind="log">
      <thead>
        <tr>
          <th>Regime</th>
          <th>Rule</th>
          <th>Covers</th>
          <th>Scope</th>
          <th>
            <ExposureMark state="exposed" />
            Exposed until
          </th>
          <th>
            <ExposureMark state="retained" />
            Retained until
          </th>
        </tr>
      </thead>
      <tbody>
        {rules.map((rule, i) => {
          const first = rules[i - 1]?.regime_code !== rule.regime_code;
          const phases = rulePhases(rule);
          return (
            <tr key={rule.code} className={first ? styles.group : undefined}>
              <td>
                {first && (
                  <Link href={regimeHref(rule.regime_code)}>
                    <Code>{rule.regime_code}</Code>
                  </Link>
                )}
              </td>
              <td>
                <Link href={regimeHref(rule.regime_code, rule.code)}>
                  <Code>{rule.code}</Code>
                </Link>
              </td>
              <td>{rule.label}</td>
              <td className="text-body-secondary">
                <Code>{rule.scope}</Code>
              </td>
              <td>{phases.exposed}</td>
              <td>{phases.retained}</td>
            </tr>
          );
        })}
      </tbody>
    </DataTable>
  );
}

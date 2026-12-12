import Link from 'next/link';

import { Field, Fields } from '@/components/admin/Fields';
import TerritoryName from '@/components/admin/TerritoryName';
import { TERRITORIES_PATH } from '@/lib/cadre/territories';
import type { Regime, RuleRead, TerritoryDetail } from '@/lib/cadre/types';
import styles from '@/styles/admin/RegimeHeader.module.scss';

/** Head a regime's page with who issued it, where its text is, and how much it covers. */
export default function RegimeHeader({
  regime,
  issuer,
  rules,
}: {
  regime: Regime;
  issuer: TerritoryDetail;
  rules: RuleRead[];
}) {
  const types = new Set(
    rules.flatMap((r) => r.position_types.map((t) => t.type)),
  );
  const issuerCode = issuer.code ?? `#${issuer.id}`;
  return (
    <div className={styles.header}>
      <Fields>
        <Field label="Code">
          <span className={styles.mono}>{regime.code}</span>
        </Field>
        <Field label="Issuer">
          <Link href={`${TERRITORIES_PATH}${issuer.id}/`}>
            <TerritoryName territory={{ ...issuer, code: issuerCode }} />
          </Link>
        </Field>
        <Field label="Source">
          {regime.source_url ? (
            <a
              href={regime.source_url}
              target="_blank"
              rel="noopener noreferrer"
              title={regime.source_url}
              className={styles.source}
            >
              {regime.source_url.replace(/^https?:\/\/(www\.)?/, '')}
            </a>
          ) : (
            'none'
          )}
        </Field>
        <Field label="Rules">{rules.length}</Field>
        <Field label="Position types linked">{types.size}</Field>
      </Fields>
      {regime.summary && <p className={styles.summary}>{regime.summary}</p>}
      <p className={styles.scope}>
        Scope is read against the issuer{' '}
        <span className={styles.mono}>{issuerCode}</span>:{' '}
        <span className={styles.mono}>domestic</span> the issuer and the
        territories within it, <span className={styles.mono}>foreign</span> any
        other territory, <span className={styles.mono}>io</span> international
        and supranational bodies, <span className={styles.mono}>any</span> no
        constraint.
      </p>
    </div>
  );
}

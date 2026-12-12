import Code from '@/components/admin/Code';
import { Field, Fields } from '@/components/admin/Fields';
import Missing from '@/components/admin/Missing';
import Num from '@/components/admin/Num';
import TerritoryLink from '@/components/admin/TerritoryLink';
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
          <Code>{regime.code}</Code>
        </Field>
        <Field label="Issuer">
          <TerritoryLink territory={{ ...issuer, code: issuerCode }} />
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
            <Missing>none</Missing>
          )}
        </Field>
        <Field label="Rules">
          <Num value={rules.length} />
        </Field>
        <Field label="Position types linked">
          <Num value={types.size} />
        </Field>
      </Fields>
      {regime.summary && <p className={styles.summary}>{regime.summary}</p>}
      <p className={styles.scope}>
        Scope is read against the issuer <Code>{issuerCode}</Code>:{' '}
        <Code>domestic</Code> the issuer and the territories within it,{' '}
        <Code>foreign</Code> any other territory, <Code>io</Code> international
        and supranational bodies, <Code>any</Code> no constraint.
      </p>
    </div>
  );
}

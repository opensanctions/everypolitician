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
      <dl className={styles.fields}>
        <div>
          <dt>Code</dt>
          <dd className={styles.mono}>{regime.code}</dd>
        </div>
        <div>
          <dt>Issuer</dt>
          <dd>
            <span className={styles.mono}>{issuerCode}</span> {issuer.label}
          </dd>
        </div>
        <div>
          <dt>Source</dt>
          <dd>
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
          </dd>
        </div>
        <div>
          <dt>Rules</dt>
          <dd>{rules.length}</dd>
        </div>
        <div>
          <dt>Position types linked</dt>
          <dd>{types.size}</dd>
        </div>
      </dl>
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

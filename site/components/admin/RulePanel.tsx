import Link from 'next/link';
import { Table } from 'react-bootstrap';

import Code from '@/components/admin/Code';
import { Field, Fields } from '@/components/admin/Fields';
import Missing from '@/components/admin/Missing';
import Num from '@/components/admin/Num';
import { POSITIONS_PATH } from '@/lib/admin/paths';
import { viewHref } from '@/lib/admin/view';
import { formatLevels, formatSpan } from '@/lib/cadre/format';
import type { RuleRead } from '@/lib/cadre/types';
import styles from '@/styles/admin/RulePanel.module.scss';

/**
 * Show one rule of a regime: its text, the officials it covers and for how long.
 *
 * `sameAs` names an earlier rule that quotes the same text, shown in place of the quote.
 */
export default function RulePanel({
  rule,
  sameAs,
  typeLabels,
}: {
  rule: RuleRead;
  sameAs?: string;
  typeLabels: Map<string, string>;
}) {
  return (
    <section
      id={rule.code}
      className={styles.panel}
      aria-labelledby={`${rule.code}-title`}
    >
      <h3 id={`${rule.code}-title`} className={styles.header}>
        <Code>{rule.code}</Code>
        {rule.label}
      </h3>
      <div className={styles.text}>
        {sameAs ? (
          <p className={styles.quote}>
            Same text as{' '}
            <a href={`#${sameAs}`}>
              <Code>{sameAs}</Code>
            </a>
            .
          </p>
        ) : (
          rule.quote && <p className={styles.quote}>“{rule.quote}”</p>
        )}
        {rule.citation && (
          <span className={styles.citation}>{rule.citation}</span>
        )}
      </div>
      <div className={styles.fields}>
        <Fields>
          <Field label="Levels">
            <Code title={rule.levels.join(', ')}>
              {formatLevels(rule.levels)}
            </Code>
          </Field>
          <Field label="Min. population">
            {rule.min_population === null ? (
              <Missing>none</Missing>
            ) : (
              <Num value={rule.min_population} />
            )}
          </Field>
          <Field label="Scope">
            <Code>{rule.scope}</Code>
          </Field>
          <Field label="Required after office">
            {formatSpan(rule.after_office_minimum)}
          </Field>
          <Field label="Retention">{formatSpan(rule.max_retention)}</Field>
        </Fields>
      </div>
      {rule.position_types.length > 0 ? (
        <Table size="sm" responsive className={styles.types}>
          <thead>
            <tr>
              <th>Position type</th>
              <th>Label</th>
              <th>Note</th>
            </tr>
          </thead>
          <tbody>
            {rule.position_types.map((link) => (
              <tr key={link.type}>
                <td>
                  <Link href={viewHref(POSITIONS_PATH, { type: link.type })}>
                    <Code>{link.type}</Code>
                  </Link>
                </td>
                <td>{typeLabels.get(link.type)}</td>
                <td className={styles.note}>{link.note}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      ) : (
        <p className={styles.empty}>No position types linked.</p>
      )}
    </section>
  );
}

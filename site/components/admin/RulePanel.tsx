import Link from 'next/link';
import { Card, CardBody, CardHeader, Table } from 'react-bootstrap';

import Code from '@/components/admin/Code';
import { Field, Fields } from '@/components/admin/Fields';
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
    <Card
      as="section"
      id={rule.code}
      className={styles.panel}
      aria-labelledby={`${rule.code}-title`}
    >
      <CardHeader as="h3" id={`${rule.code}-title`}>
        <Code>{rule.code}</Code>
        {rule.label}
      </CardHeader>
      <CardBody className={`${styles.text} pb-0`}>
        {sameAs ? (
          <p className="m-0 text-body-secondary">
            Same text as{' '}
            <a href={`#${sameAs}`}>
              <Code>{sameAs}</Code>
            </a>
            .
          </p>
        ) : (
          rule.quote && (
            <p className="m-0 text-body-secondary">“{rule.quote}”</p>
          )
        )}
        {rule.citation && (
          <span className="small text-body-secondary">{rule.citation}</span>
        )}
      </CardBody>
      <CardBody>
        <Fields>
          <Field label="Levels">
            <Code title={rule.levels.join(', ')}>
              {formatLevels(rule.levels)}
            </Code>
          </Field>
          <Field label="Min. population">
            <Num value={rule.min_population} missing="none" />
          </Field>
          <Field label="Scope">
            <Code>{rule.scope}</Code>
          </Field>
          <Field label="Required after office">
            {formatSpan(rule.after_office_minimum)}
          </Field>
          <Field label="Permitted after office">
            {formatSpan(rule.after_office_maximum)}
          </Field>
        </Fields>
      </CardBody>
      {rule.position_types.length > 0 ? (
        <Table size="sm" responsive className="m-0 border-top">
          <thead>
            <tr>
              <th>Position type</th>
              <th>Label</th>
              <th>Note</th>
            </tr>
          </thead>
          <tbody className="align-top">
            {rule.position_types.map((link) => (
              <tr key={link.type}>
                <td>
                  <Link href={viewHref(POSITIONS_PATH, { type: link.type })}>
                    <Code>{link.type}</Code>
                  </Link>
                </td>
                <td>{typeLabels.get(link.type)}</td>
                <td className="text-body-secondary">{link.note}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      ) : (
        <p className="m-0 py-2 px-3 border-top text-body-secondary">
          No position types linked.
        </p>
      )}
    </Card>
  );
}

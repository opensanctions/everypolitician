import Hint from '@/components/admin/Hint';
import type { RuleRead } from '@/lib/cadre/types';
import styles from '@/styles/admin/RuleToc.module.scss';

/** List a regime's rules beside them, each a jump to its panel. */
export default function RuleToc({ rules }: { rules: RuleRead[] }) {
  return (
    <nav className={styles.toc} aria-labelledby="rule-toc-title">
      <h2 id="rule-toc-title" className={styles.title}>
        Rules <span className="text-body-tertiary">{rules.length}</span>
      </h2>
      {rules.map((rule) => (
        <Hint key={rule.code} text={rule.label}>
          <a href={`#${rule.code}`} className={styles.link}>
            {rule.code}
          </a>
        </Hint>
      ))}
    </nav>
  );
}

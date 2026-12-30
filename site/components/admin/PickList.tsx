import Code from '@/components/admin/Code';
import styles from '@/styles/admin/PickList.module.scss';

/** One row of a picker: a mono code column, the label, and a muted detail. */
export type PickOption = {
  key: string;
  code?: string | null;
  label: React.ReactNode;
  detail?: React.ReactNode;
  muted?: boolean;
};

/**
 * List a picker's options in one grid, the picked one marked; a click picks one.
 *
 * Used inside a form, by a dialog that picks one value or by a field that picks
 * one beside others. `current` is marked as the value stored now.
 */
export default function PickList({
  options,
  picked,
  current = null,
  onPick,
}: {
  options: PickOption[];
  picked: string | null;
  current?: string | null;
  onPick: (key: string) => void;
}) {
  return (
    <div className={styles.options}>
      {options.map((option) => (
        <button
          key={option.key}
          type="button"
          className={[
            styles.option,
            option.key === picked && styles.picked,
            option.muted && 'text-body-tertiary',
          ]
            .filter(Boolean)
            .join(' ')}
          aria-pressed={option.key === picked}
          onClick={() => onPick(option.key)}
        >
          <Code>{option.code}</Code>
          <span>
            {option.label}
            {option.key === current && (
              <span className="small text-body-secondary"> · current</span>
            )}
          </span>
          <span className="small text-body-secondary">{option.detail}</span>
        </button>
      ))}
    </div>
  );
}

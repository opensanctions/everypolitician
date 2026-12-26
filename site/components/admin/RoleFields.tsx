import { FormCheck } from 'react-bootstrap';

import Code from '@/components/admin/Code';
import { ROLES } from '@/lib/cadre/roles';
import styles from '@/styles/admin/RoleFields.module.scss';

/** Offer every role as a checkbox named `role`, each with what it lets an account do. */
export default function RoleFields({ checked }: { checked: string[] }) {
  return (
    <fieldset className="d-flex flex-column gap-2">
      <legend className="mb-1 fs-6 fw-semibold">Roles</legend>
      {ROLES.map((role) => (
        <FormCheck
          key={role.code}
          id={`role-${role.code}`}
          className={styles.role}
          type="checkbox"
          name="role"
          value={role.code}
          defaultChecked={checked.includes(role.code)}
          label={
            <>
              <Code>{role.code}</Code>
              <span className="text-body-secondary">{role.text}</span>
            </>
          }
        />
      ))}
    </fieldset>
  );
}

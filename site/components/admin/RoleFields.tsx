import { FormCheck } from 'react-bootstrap';

import { ROLES } from '@/lib/cadre/roles';
import styles from '@/styles/admin/RoleFields.module.scss';

/** Offer every role as a checkbox named `role`, each with what it lets an account do. */
export default function RoleFields({ checked }: { checked: string[] }) {
  return (
    <fieldset className={styles.roles}>
      <legend className={styles.legend}>Roles</legend>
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
              <span className={styles.code}>{role.code}</span>
              <span className="text-muted">{role.text}</span>
            </>
          }
        />
      ))}
    </fieldset>
  );
}

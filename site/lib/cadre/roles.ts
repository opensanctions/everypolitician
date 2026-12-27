/** What each role lets an account do, as admin picks roles. Keep in step with `ROLES` in cadre's `authz.py`. */
export const ROLES = [
  {
    code: 'data-viewer',
    text: 'Reads every resource except accounts and the audit log. Every other role reads the same.',
  },
  {
    code: 'data-editor',
    text: 'Reads as data-viewer, and writes persons, positions, bodies and tenures. No territories.',
  },
  {
    code: 'policy-editor',
    text: 'Reads as data-viewer, and writes territories, regimes, rules, body types and position types.',
  },
  {
    code: 'admin',
    text: 'Every permission: accounts, the audit log, and removal decisions on persons.',
  },
] as const;

export const ADMIN = 'admin';
export const DATA_VIEWER = 'data-viewer';
export const DATA_EDITOR = 'data-editor';
export const POLICY_EDITOR = 'policy-editor';

/** Whether an account is an admin, who alone manages accounts and reads the audit log. */
export function isAdmin(account: { roles: string[] }): boolean {
  return account.roles.includes(ADMIN);
}

/** Whether an account reads cadre's data, as admin's views of it need: every role does. */
export function canRead(account: { roles: string[] }): boolean {
  return account.roles.some((role) => ROLES.some(({ code }) => code === role));
}

/** Whether an account writes persons, positions, bodies and tenures, as admin's edit dialogs need. */
export function canEditData(account: { roles: string[] }): boolean {
  return account.roles.some((role) => role === ADMIN || role === DATA_EDITOR);
}

/** Whether an account writes territories, regimes, rules and the type lists, as their edit dialogs need. */
export function canEditPolicy(account: { roles: string[] }): boolean {
  return account.roles.some((role) => role === ADMIN || role === POLICY_EDITOR);
}

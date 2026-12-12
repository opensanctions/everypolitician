import type { ErrorItem } from '@/lib/cadre/types';

/** A refused or failed cadre call, carrying cadre's own sentence for it. */
export class CadreError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
    readonly errors: ErrorItem[] = [],
  ) {
    super(detail);
    this.name = 'CadreError';
  }
}

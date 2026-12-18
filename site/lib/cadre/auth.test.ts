import { afterEach, describe, expect, it, vi } from 'vitest';

import { siteCredential, userCredential } from '@/lib/cadre/auth';

const requestHeaders = vi.hoisted(() => ({ value: new Headers() }));

vi.mock('next/headers', () => ({
  headers: async () => requestHeaders.value,
}));

describe('userCredential', () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it.each([
    {
      name: 'forwards the IAP assertion',
      env: 'production',
      devSecret: 'cadre_dev',
      assertion: 'jwt',
      expected: { Authorization: 'IAP jwt' },
    },
    {
      name: 'sends the dev secret in development without IAP',
      env: 'development',
      devSecret: 'cadre_dev',
      assertion: null,
      expected: { Authorization: 'Bearer cadre_dev' },
    },
    {
      name: 'refuses the dev secret outside development',
      env: 'production',
      devSecret: 'cadre_dev',
      assertion: null,
      expected: null,
    },
    {
      name: 'refuses a request with no credential',
      env: 'development',
      devSecret: '',
      assertion: null,
      expected: null,
    },
  ])('$name', async ({ env, devSecret, assertion, expected }) => {
    vi.stubEnv('NODE_ENV', env);
    vi.stubEnv('CADRE_DEV_SECRET', devSecret);
    requestHeaders.value = new Headers(
      assertion ? { 'x-goog-iap-jwt-assertion': assertion } : {},
    );
    if (expected) {
      await expect(userCredential()).resolves.toEqual(expected);
    } else {
      await expect(userCredential()).rejects.toThrow();
    }
  });
});

describe('siteCredential', () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it.each([
    ['production', 'cadre_site', 'cadre_dev', 'Bearer cadre_site'],
    ['development', '', 'cadre_dev', 'Bearer cadre_dev'],
    ['production', '', 'cadre_dev', null],
  ])(
    'in %s with site secret %j uses %s',
    (env, siteSecret, devSecret, expected) => {
      vi.stubEnv('NODE_ENV', env);
      vi.stubEnv('CADRE_SITE_SECRET', siteSecret);
      vi.stubEnv('CADRE_DEV_SECRET', devSecret);
      if (expected) {
        expect(siteCredential()).toEqual({ Authorization: expected });
      } else {
        expect(() => siteCredential()).toThrow();
      }
    },
  );
});

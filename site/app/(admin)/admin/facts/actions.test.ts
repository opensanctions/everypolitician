import { describe, expect, it, vi } from 'vitest';

import {
  deprecateFactAction,
  retireFactAction,
  writeFactsAction,
} from '@/app/(admin)/admin/facts/actions';

const fetched = vi.hoisted(() => vi.fn());
vi.mock('@/lib/cadre/client', () => ({ cadreFetch: fetched }));
vi.mock('next/cache', () => ({ refresh: vi.fn() }));

function form(entries: [string, string][]): FormData {
  const data = new FormData();
  for (const [key, value] of entries) data.append(key, value);
  return data;
}

describe('fact actions', () => {
  it('write the rows with a value as one block on the chosen record, with the shared source and rank', async () => {
    fetched.mockReset();
    await writeFactsAction(
      form([
        ['resource', 'position'],
        ['record', 'mysociety-ep/member-bundestag'],
        ['source_url', 'https://www.bundestag.de/'],
        ['rank', 'authority'],
        ['note', 'From the Bundestag'],
        ['property', 'alias'],
        ['value', 'MdB'],
        ['lang', 'deu'],
        ['property', ''],
        ['value', ' '],
        ['lang', ''],
        ['property', 'alias'],
        ['value', ''],
        ['lang', 'deu'],
        ['property', 'alias'],
        ['value', 'Bundestagsabgeordneter'],
        ['lang', ''],
      ]),
    );
    const support = {
      source_url: 'https://www.bundestag.de/',
      rank: 'authority',
    };
    expect(fetched).toHaveBeenCalledWith(
      '/positions/r/mysociety-ep/member-bundestag',
      {
        method: 'PATCH',
        body: {
          facts: {
            alias: [
              { value: 'MdB', lang: 'deu', ...support },
              { value: 'Bundestagsabgeordneter', lang: null, ...support },
            ],
          },
          audit: { note: 'From the Bundestag' },
        },
      },
    );
  });

  it('deprecate a value by writing its claim again as deprecated on its record', async () => {
    fetched.mockReset();
    await deprecateFactAction(
      form([
        ['resource', 'person'],
        ['record', 'wikidata/Q57289'],
        ['property', 'country'],
        ['value', 'us'],
        ['lang', ''],
        ['source_url', ''],
        ['note', ''],
      ]),
    );
    expect(fetched).toHaveBeenCalledWith('/persons/r/wikidata/Q57289', {
      method: 'PATCH',
      body: {
        facts: {
          country: [
            { value: 'us', lang: null, source_url: null, rank: 'deprecated' },
          ],
        },
        audit: undefined,
      },
    });
  });

  it('retire a fact by id, with the note', async () => {
    fetched.mockReset();
    await retireFactAction(
      form([
        ['id', '88107'],
        ['note', 'A typo'],
      ]),
    );
    expect(fetched).toHaveBeenCalledWith('/facts/88107', {
      method: 'DELETE',
      query: { note: 'A typo' },
    });
  });
});

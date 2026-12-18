import DataTable from '@/components/admin/DataTable';
import FilterLink from '@/components/admin/FilterLink';
import Id from '@/components/admin/Id';
import Missing from '@/components/admin/Missing';
import PartialDate from '@/components/admin/PartialDate';
import PersonLink from '@/components/admin/PersonLink';
import SortHeader, { type TableSorting } from '@/components/admin/SortHeader';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryName from '@/components/admin/TerritoryName';
import { personsHref } from '@/lib/cadre/persons';
import type { ListSort, PersonRead, TerritoryDetail } from '@/lib/cadre/types';

/**
 * List one page of persons with their dates, countries and status.
 *
 * A person's countries are those they are a national or citizen of and those their
 * offices lie in; each links to the people of that country, so the rows are also a
 * way across the list.
 */
export default function PersonsTable({
  persons,
  countries,
  sorting,
}: {
  persons: PersonRead[];
  countries: Map<number, TerritoryDetail>;
  sorting?: TableSorting<ListSort>;
}) {
  return (
    <DataTable>
      <thead>
        <tr>
          <SortHeader column="label" sorting={sorting}>
            Name
          </SortHeader>
          <th>Born</th>
          <th>Died</th>
          <th>Country</th>
          <th>Status</th>
          <SortHeader column="changed" sorting={sorting}>
            Changed
          </SortHeader>
          <SortHeader column="created" sorting={sorting}>
            Created
          </SortHeader>
        </tr>
      </thead>
      <tbody>
        {persons.map((person) => (
          <tr key={person.id}>
            <td>
              <PersonLink person={person} />
            </td>
            <td>
              <PartialDate value={person.birth_date} />
            </td>
            <td>
              <PartialDate value={person.death_date} missing="no date" />
            </td>
            <td>
              {person.country_ids.length === 0 ? (
                <Missing>none</Missing>
              ) : (
                <span className="d-inline-flex flex-wrap gap-2">
                  {person.country_ids.map((id) => {
                    const country = countries.get(id);
                    return (
                      <FilterLink
                        key={id}
                        href={personsHref({ territory: [id] })}
                      >
                        {country ? (
                          <TerritoryName territory={country} />
                        ) : (
                          <Id id={id} />
                        )}
                      </FilterLink>
                    );
                  })}
                </span>
              )}
            </td>
            <td>
              <StatusText status={person.status} />
            </td>
            <td>
              <Stamp at={person.changed_at} />
            </td>
            <td>
              <Stamp at={person.created_at} />
            </td>
          </tr>
        ))}
      </tbody>
    </DataTable>
  );
}

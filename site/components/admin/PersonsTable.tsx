import DataTable from '@/components/admin/DataTable';
import PartialDate from '@/components/admin/PartialDate';
import PersonLink from '@/components/admin/PersonLink';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import type { PersonRead } from '@/lib/cadre/types';

/** List one page of persons with their dates of birth and death and their status. */
export default function PersonsTable({ persons }: { persons: PersonRead[] }) {
  return (
    <DataTable>
      <thead>
        <tr>
          <th>Name</th>
          <th>Born</th>
          <th>Died</th>
          <th>Status</th>
          <th>Changed</th>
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
              {person.death_date && <PartialDate value={person.death_date} />}
            </td>
            <td>
              <StatusText status={person.status} />
            </td>
            <td>
              <Stamp at={person.changed_at} />
            </td>
          </tr>
        ))}
      </tbody>
    </DataTable>
  );
}

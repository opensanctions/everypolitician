import { Metadata } from 'next';
import { redirect } from 'next/navigation';

import { deletePersonAction } from '@/app/(admin)/admin/people/[id]/actions';
import DeleteButton from '@/components/admin/DeleteButton';
import DetailTabs from '@/components/admin/DetailTabs';
import { Field, Fields } from '@/components/admin/Fields';
import Notice from '@/components/admin/Notice';
import PartialDate from '@/components/admin/PartialDate';
import PersonRemove from '@/components/admin/PersonRemove';
import Picked from '@/components/admin/Picked';
import Refused from '@/components/admin/Refused';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import Toolbar from '@/components/admin/Toolbar';
import { PERSONS_PATH, personHref } from '@/lib/admin/paths';
import { getMe } from '@/lib/cadre/accounts';
import { formatRef } from '@/lib/cadre/format';
import { countAll } from '@/lib/cadre/client';
import { getPersonExposure } from '@/lib/cadre/exposure';
import { loadPerson } from '@/lib/cadre/persons';
import { canEditData, isAdmin } from '@/lib/cadre/roles';

type Props = React.PropsWithChildren<{ params: Promise<{ id: string }> }>;

const PARENT = { href: PERSONS_PATH, label: 'People' };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const loaded = await loadPerson((await params).id);
  if ('refused' in loaded) return { title: 'Person' };
  return { title: loaded.item.label ?? `Person #${loaded.item.id}` };
}

export default async function PersonLayout({ params, children }: Props) {
  const { id } = await params;
  const loaded = await loadPerson(id);
  if ('refused' in loaded) {
    return (
      <Refused title="Person" parent={PARENT}>
        {loaded.refused}
      </Refused>
    );
  }
  const person = loaded.item;
  // cadre answers a merged-away id with the survivor; show it at its own address.
  if (String(person.id) !== id) redirect(personHref(person.id));

  const me = await getMe();
  // cadre withholds all but the id, status and records of a restricted person from
  // anyone but admin, who alone decides about removals.
  const withheld = person.status === 'restricted' && !isAdmin(me);
  const [tenures, exposure, history] = await Promise.all([
    countAll('/tenures', { person: person.id }),
    withheld ? null : getPersonExposure(person.id),
    isAdmin(me) ? countAll(`/persons/${person.id}/history`) : null,
  ]);
  const facts = Object.values(person.facts).flat().length;
  const base = personHref(person.id);

  return (
    <>
      <Toolbar
        title={person.label ?? `Person #${person.id}`}
        parent={PARENT}
        meta={formatRef(person.id)}
      >
        <span className="small text-body-secondary">
          changed <Stamp at={person.changed_at} />
        </span>
        {isAdmin(me) && (
          <PersonRemove
            id={person.id}
            name={person.label ?? `Person #${person.id}`}
            status={person.status}
          />
        )}
        {canEditData(me) && (
          <DeleteButton
            noun="person"
            id={person.id}
            action={deletePersonAction}
          >
            To stop processing a person&rsquo;s data, use Remove… instead.
          </DeleteButton>
        )}
      </Toolbar>
      <div className="p-4">
        <Fields>
          <Field label="Status">
            <StatusText status={person.status} />
          </Field>
          <Field label="Born">
            <PartialDate value={person.birth_date} />
            <Picked from="Picked from the birthDate facts: the earliest of the most precise values" />
          </Field>
          <Field label="Died">
            <PartialDate value={person.death_date} missing="no date" />
            <Picked from="Picked from the deathDate facts: the earliest of the most precise values" />
          </Field>
          <Field label="Created">
            <Stamp at={person.created_at} />
          </Field>
        </Fields>
      </div>
      {withheld && (
        <Notice>
          This person is restricted: their details are withheld while the
          dispute is open.
        </Notice>
      )}
      <DetailTabs
        tabs={[
          { label: 'Facts', href: base, count: facts },
          { label: 'Tenures', href: `${base}tenures/`, count: tenures },
          {
            label: 'Exposure',
            href: `${base}exposure/`,
            count: exposure?.regimes.length,
          },
          { label: 'Similar', href: `${base}similar/` },
          {
            label: 'Records',
            href: `${base}records/`,
            count: person.records.length,
          },
          ...(history === null
            ? []
            : [{ label: 'History', href: `${base}history/`, count: history }]),
        ]}
      />
      <div className="pt-3 px-4 pb-4">{children}</div>
    </>
  );
}

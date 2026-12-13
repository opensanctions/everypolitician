import { Card, CardBody, CardHeader } from 'react-bootstrap';

import Id from '@/components/admin/Id';
import Code from '@/components/admin/Code';
import { Field, Fields } from '@/components/admin/Fields';
import Missing from '@/components/admin/Missing';
import MySecretButton from '@/components/admin/MySecretButton';
import Stamp from '@/components/admin/Stamp';
import type { Account } from '@/lib/cadre/types';

/** Show the signed-in account as cadre sees it at `/me`, with a way to make a personal secret. */
export default function SignedInPanel({ me }: { me: Account }) {
  return (
    <Card as="section" aria-labelledby="signed-in-title">
      <CardHeader as="h2" id="signed-in-title">
        Signed in as
      </CardHeader>
      <CardBody>
        <Fields>
          <Field label="Name">
            {me.name} <Id id={me.id} />
          </Field>
          <Field label="Email">
            {me.email ? <Code>{me.email}</Code> : <Missing>none</Missing>}
          </Field>
          <Field label="Roles">
            <Code>{me.roles.join(', ')}</Code>
          </Field>
          <Field label="Created">
            <Stamp at={me.created_at} />
          </Field>
          <Field label="Personal secret">
            <MySecretButton name={me.name} />
          </Field>
        </Fields>
      </CardBody>
    </Card>
  );
}

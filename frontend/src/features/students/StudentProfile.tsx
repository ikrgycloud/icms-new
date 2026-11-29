import { useState } from 'react';
import { Button, Checkbox, FormControlLabel } from '@mui/material';
import ArrowBack from '@mui/icons-material/ArrowBack';
import { Link, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import { Empty, Field, FormDialog, PageHeading, QueryView, formText, formatDate } from '../../components/ui';

type ContactKind = 'guardian' | 'emergency';
type Contact = {
  id: string; kind: ContactKind; name: string; relationship: string; phone: string | null;
  email: string | null; address: string | null; is_primary: boolean;
};
type Profile = {
  student_id: string; legal_name: string; registration_number: string; intake: string;
  preferred_name: string | null; birth_date: string | null; email: string | null; phone: string | null;
  address: string | null; version: number; updated_at: string | null; contacts: Contact[];
};
type Dialog = { type: 'profile'; version: number }
  | { type: 'contact'; version: number; kind: ContactKind; contact?: Contact }
  | { type: 'remove'; version: number; contact: Contact };

const contactGroups = [
  { kind: 'guardian', title: 'Guardians', singular: 'guardian' },
  { kind: 'emergency', title: 'Emergency contacts', singular: 'emergency contact' },
] as const;

function ContactFields({ data, requiredPhone = false }: { data: Profile | Contact | undefined; requiredPhone?: boolean }) {
  return <>
    <Field name="phone" label="Phone" type="tel" required={requiredPhone} defaultValue={data?.phone ?? ''}
      slotProps={{ htmlInput: { maxLength: 32 } }} />
    <Field name="email" label="Email" type="email" defaultValue={data?.email ?? ''}
      slotProps={{ htmlInput: { maxLength: 200 } }} />
    <Field name="address" label="Address" multiline minRows={2} defaultValue={data?.address ?? ''}
      slotProps={{ htmlInput: { maxLength: 400 } }} />
  </>;
}

function contactDetails(form: FormData) {
  return { phone: formText(form, 'phone') || null, email: formText(form, 'email') || null, address: formText(form, 'address') || null };
}

export function StudentProfile() {
  const { studentId } = useParams();
  const path = `/students/${studentId}/profile`;
  const record = useGroupQuery<Profile>(path);
  const canList = useCan('student.read');
  const canManage = useCan('student.profile.manage');
  const write = useGroupWrite();
  const [dialog, setDialog] = useState<Dialog>();
  const close = () => setDialog(undefined);

  return <QueryView query={record}>{(profile) => <>
    {canList && <Button component={Link} to="/students" startIcon={<ArrowBack />} className="back-link">Student records</Button>}
    <PageHeading title={profile.legal_name} description={`${profile.registration_number} · ${profile.intake}`} />
    <section className="panel detail-panel" aria-labelledby="profile-details">
      <h2 id="profile-details">Personal profile</h2>
      <dl className="record-details">
        <dt>Preferred name</dt><dd>{profile.preferred_name ?? '—'}</dd>
        <dt>Date of birth</dt><dd>{profile.birth_date ? formatDate(profile.birth_date) : '—'}</dd>
        <dt>Phone</dt><dd>{profile.phone ?? '—'}</dd>
        <dt>Email</dt><dd>{profile.email ?? '—'}</dd>
        <dt>Address</dt><dd>{profile.address ?? '—'}</dd>
        {profile.updated_at && <><dt>Last updated</dt><dd>{formatDate(profile.updated_at)}</dd></>}
      </dl>
      {canManage && <Button variant="outlined" onClick={() => setDialog({ type: 'profile', version: profile.version })}>Edit profile</Button>}
    </section>
    {contactGroups.map(({ kind, title, singular }) => {
      const contacts = profile.contacts.filter((item) => item.kind === kind);
      return <section className="panel" key={kind} aria-labelledby={`${kind}-heading`}>
        <div className="panel-heading">
          <h2 id={`${kind}-heading`}>{title}</h2>
          {canManage && <Button variant="contained" onClick={() => setDialog({ type: 'contact', kind, version: profile.version })}>Add {singular}</Button>}
        </div>
        {contacts.length ? <div className="table-wrap"><table>
          <thead><tr><th>Name</th><th>Relationship</th><th>Phone</th><th>Email</th><th>Address</th>{canManage && <th>Actions</th>}</tr></thead>
          <tbody>{contacts.map((item) => <tr key={item.id}>
            <td><strong>{item.name}</strong>{item.is_primary && <small className="table-subtitle">Primary</small>}</td>
            <td>{item.relationship}</td><td>{item.phone ?? '—'}</td><td>{item.email ?? '—'}</td><td>{item.address ?? '—'}</td>
            {canManage && <td>
              <Button size="small" onClick={() => setDialog({ type: 'contact', kind, contact: item, version: profile.version })}>Edit</Button>
              <Button size="small" onClick={() => setDialog({ type: 'remove', contact: item, version: profile.version })}>Remove</Button>
            </td>}
          </tr>)}</tbody>
        </table></div> : <Empty title={`No ${title.toLowerCase()} recorded`} />}
      </section>;
    })}
    {dialog?.type === 'profile' && <FormDialog title="Edit personal profile" close={close} submit={(form) => write(path, 'PATCH', {
      version: dialog.version, preferred_name: formText(form, 'preferred_name') || null,
      birth_date: formText(form, 'birth_date') || null, ...contactDetails(form),
    })}>
      <Field name="preferred_name" label="Preferred name" defaultValue={profile.preferred_name ?? ''}
        slotProps={{ htmlInput: { maxLength: 160 } }} />
      <Field name="birth_date" label="Date of birth" type="date" defaultValue={profile.birth_date ?? ''}
        slotProps={{ inputLabel: { shrink: true } }} />
      <ContactFields data={profile} />
    </FormDialog>}
    {dialog?.type === 'contact' && <FormDialog
      title={`${dialog.contact ? 'Edit' : 'Add'} ${dialog.kind === 'guardian' ? 'guardian' : 'emergency contact'}`}
      close={close} submit={(form) => write(
        `${path}/contacts${dialog.contact ? `/${dialog.contact.id}` : ''}`, dialog.contact ? 'PUT' : 'POST',
        { version: dialog.version, kind: dialog.kind, name: formText(form, 'name'), relationship: formText(form, 'relationship'),
          ...contactDetails(form), is_primary: form.has('is_primary') },
      )}>
      <Field name="name" label="Full name" required defaultValue={dialog.contact?.name ?? ''}
        slotProps={{ htmlInput: { maxLength: 160 } }} />
      <Field name="relationship" label="Relationship" required defaultValue={dialog.contact?.relationship ?? ''}
        slotProps={{ htmlInput: { maxLength: 80 } }} />
      {dialog.kind === 'guardian' && <p>Enter a phone number or email for this guardian.</p>}
      <ContactFields requiredPhone={dialog.kind === 'emergency'} data={dialog.contact} />
      <FormControlLabel label="Primary contact" control={<Checkbox name="is_primary" defaultChecked={dialog.contact?.is_primary ?? false} />} />
    </FormDialog>}
    {dialog?.type === 'remove' && <FormDialog title="Remove contact" submitLabel="Remove contact" close={close}
      submit={() => write(`${path}/contacts/${dialog.contact.id}?version=${dialog.version}`, 'DELETE')}>
      <p>Remove {dialog.contact.name} from this student's contact list?</p>
    </FormDialog>}
  </>}</QueryView>;
}

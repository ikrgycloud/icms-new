import { useState } from 'react';
import { Button } from '@mui/material';
import ArrowBack from '@mui/icons-material/ArrowBack';
import { Link, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite, useInstitutions, useWorkspace } from '../../app/workspace';
import { Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SearchField, SelectField, StatusPill, formText, formatDate } from '../../components/ui';
import { params } from '../../services/api';
import type { Page } from '../../services/types';

type Alumnus = {
  student_id: string; name: string; registration_number: string; institution_name: string; credential: string;
  award_date: string; employer: string | null; position: string | null; archived: boolean;
};
type Profile = Alumnus & { contact_email: string | null; employment_city: string | null; converted_at: string; version: number };
type Dialog = { kind: 'convert' } | { kind: 'edit' | 'archive'; profile: Profile };

export function AlumniDirectory() {
  const { access } = useWorkspace();
  const [q, setQ] = useState('');
  const [institution, setInstitution] = useState('');
  const [year, setYear] = useState('');
  const [status, setStatus] = useState('active');
  const [offset, setOffset] = useState(0);
  const isGroup = access?.scope_kind === 'group';
  const institutions = useInstitutions(isGroup);
  const validYear = /^\d{4}$/.test(year) && Number(year) >= 1900;
  const alumni = useGroupQuery<Page<Alumnus>>(`/alumni${params({ q, institution, status, offset, graduation_year: validYear ? year : undefined })}`);

  return <>
    <PageHeading title="Alumni directory" />
    <section className="panel">
      <div className="filters">
        <SearchField label="Search alumni" value={q} onChange={(value) => { setQ(value); setOffset(0); }} />
        {isGroup && <SelectField label="Institution" placeholder="All institutions" options={institutions.data ?? []} value={institution}
          onChange={(event) => { setInstitution(event.target.value); setOffset(0); }} />}
        <Field label="Graduation year" value={year} error={year !== '' && !validYear} helperText={year !== '' && !validYear ? 'Enter a four-digit year' : undefined}
          onChange={(event) => { setYear(event.target.value); setOffset(0); }} slotProps={{ htmlInput: { maxLength: 4, inputMode: 'numeric' } }} />
        <SelectField label="Directory status" placeholder="All statuses" value={status} options={[{ id: 'active', name: 'Active' }, { id: 'archived', name: 'Archived' }]}
          onChange={(event) => { setStatus(event.target.value); setOffset(0); }} />
      </div>
      <QueryView query={alumni}>{(data) => <>
        {data.items.length ? <div className="table-wrap"><table>
          <thead><tr><th>Graduate</th><th>Institution</th><th>Qualification</th><th>Award date</th><th>Employment</th><th>Status</th></tr></thead>
          <tbody>{data.items.map((item) => <tr key={item.student_id}>
            <td><Link className="table-link" to={`/alumni/${item.student_id}`}>{item.name}</Link><small className="table-subtitle">{item.registration_number}</small></td>
            <td>{item.institution_name}</td><td>{item.credential}</td><td>{formatDate(item.award_date)}</td>
            <td>{[item.position, item.employer].filter(Boolean).join(' · ') || '—'}</td>
            <td><StatusPill status={item.archived ? 'archived' : 'active'} /></td>
          </tr>)}</tbody>
        </table></div> : <Empty title="No alumni match this view" />}
        <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
      </>}</QueryView>
    </section>
  </>;
}

export function AlumniRecord() {
  const { studentId } = useParams();
  const path = `/alumni/${studentId}`;
  const record = useGroupQuery<Profile | null>(path);
  const canManage = useCan('alumni.manage');
  const canReadGraduation = useCan('graduation.read');
  const write = useGroupWrite();
  const [dialog, setDialog] = useState<Dialog>();
  const close = () => setDialog(undefined);

  return <>
    <Button component={Link} to="/alumni" startIcon={<ArrowBack />} className="back-link">Alumni directory</Button>
    <QueryView query={record}>{(profile) => <>
      <PageHeading title={profile?.name ?? 'Alumni record'} description={profile?.registration_number}>
        {profile && <StatusPill status={profile.archived ? 'archived' : 'active'} />}
        {canReadGraduation && <Button component={Link} to={`/students/${studentId}/graduation`}>View graduation</Button>}
        {profile === null && canManage && <Button variant="contained" onClick={() => setDialog({ kind: 'convert' })}>Convert to alumni</Button>}
      </PageHeading>
      {profile ? <section className="panel detail-panel">
        <h2>Alumni details</h2>
        <dl className="record-details">
          <dt>Institution</dt><dd>{profile.institution_name}</dd>
          <dt>Qualification</dt><dd>{profile.credential}</dd>
          <dt>Award date</dt><dd>{formatDate(profile.award_date)}</dd>
          <dt>Alumni since</dt><dd>{formatDate(profile.converted_at)}</dd>
          <dt>Contact email</dt><dd>{profile.contact_email ?? '—'}</dd>
          <dt>Employer</dt><dd>{profile.employer ?? '—'}</dd>
          <dt>Position</dt><dd>{profile.position ?? '—'}</dd>
          <dt>Work location</dt><dd>{profile.employment_city ?? '—'}</dd>
        </dl>
        {canManage && <div className="row-actions">
          <Button variant="outlined" onClick={() => setDialog({ kind: 'edit', profile })}>Edit alumni details</Button>
          <Button onClick={() => setDialog({ kind: 'archive', profile })}>{profile.archived ? 'Restore to directory' : 'Archive alumni record'}</Button>
        </div>}
      </section> : <Empty title="This graduate has no alumni record" />}
    </>}</QueryView>
    {dialog?.kind === 'convert' && <FormDialog title="Convert graduate to alumni" submitLabel="Create alumni record" close={close} submit={() => write(path, 'PUT')}>
      <p>Add this graduate to the alumni directory using their existing student identity and awarded qualification.</p>
    </FormDialog>}
    {dialog?.kind === 'edit' && <FormDialog title="Edit alumni details" close={close} submit={(form) => write(path, 'PATCH', {
      version: dialog.profile.version, contact_email: formText(form, 'contact_email') || null,
      employer: formText(form, 'employer') || null, position: formText(form, 'position') || null,
      employment_city: formText(form, 'employment_city') || null,
    })}>
      <Field name="contact_email" label="Contact email" type="email" defaultValue={dialog.profile.contact_email ?? ''} slotProps={{ htmlInput: { maxLength: 200 } }} />
      <Field name="employer" label="Employer" defaultValue={dialog.profile.employer ?? ''} slotProps={{ htmlInput: { maxLength: 160 } }} />
      <Field name="position" label="Position" defaultValue={dialog.profile.position ?? ''} slotProps={{ htmlInput: { maxLength: 120 } }} />
      <Field name="employment_city" label="Work location" defaultValue={dialog.profile.employment_city ?? ''} slotProps={{ htmlInput: { maxLength: 120 } }} />
    </FormDialog>}
    {dialog?.kind === 'archive' && <FormDialog title={dialog.profile.archived ? 'Restore to directory' : 'Archive alumni record'}
      submitLabel={dialog.profile.archived ? 'Restore alumni record' : 'Confirm archive'} close={close}
      submit={() => write(path, 'PATCH', { version: dialog.profile.version, archived: !dialog.profile.archived })}>
      <p>{dialog.profile.archived ? 'Show this graduate in the active alumni directory.' : 'Move this graduate to the archived directory while retaining their record.'}</p>
    </FormDialog>}
  </>;
}

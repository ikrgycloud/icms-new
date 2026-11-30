import { useState } from 'react';
import { Button } from '@mui/material';
import Add from '@mui/icons-material/Add';
import ArrowBack from '@mui/icons-material/ArrowBack';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite, useInstitutions, useWorkspace } from '../app/workspace';
import {
  Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SearchField, SelectField, StatusPill, formatDate, formText,
} from '../components/ui';
import { params } from '../services/api';
import type { Application, Named, Page, Student } from '../services/types';
import { InstitutionField } from './Approvals';

const pipeline = [
  ['draft', 'Draft'], ['in_review', 'In review'], ['approved', 'Approved'], ['rejected', 'Rejected'],
  ['offered', 'Offered'], ['accepted', 'Accepted'], ['enrolled', 'Enrolled'], ['withdrawn', 'Withdrawn'],
];

const standings = [
  { id: 'active', name: 'Active' }, { id: 'detained', name: 'Detained' }, { id: 'suspended', name: 'Suspended' },
  { id: 'absconded', name: 'Absconded' }, { id: 'discontinued', name: 'Discontinued' }, { id: 'expired', name: 'Expired registration' },
  { id: 'graduated', name: 'Graduated' },
];

function ApplicationForm({ item, close }: { item?: Application; close: () => void }) {
  const write = useGroupWrite();
  const navigate = useNavigate();
  return <FormDialog title={item ? 'Edit draft application' : 'Create an application'} close={close}
    submitLabel={item ? 'Save draft' : 'Create draft'} submit={async (form) => {
      const applicant = { applicant_name: formText(form, 'applicant_name'), email: formText(form, 'email'), intake: formText(form, 'intake') };
      if (item) return write(`/admissions/${item.id}`, 'PATCH', { ...applicant, version: item.version });
      const created = await write<Application>('/admissions', 'POST', { ...applicant, institution_id: formText(form, 'institution_id') });
      navigate(`/admissions/${created.id}`);
    }}>
    {!item && <InstitutionField />}
    <Field label="Applicant name" name="applicant_name" defaultValue={item?.applicant_name ?? ''} required
      slotProps={{ htmlInput: { maxLength: 160 } }} />
    <Field label="Email" name="email" type="email" defaultValue={item?.email ?? ''} required
      slotProps={{ htmlInput: { maxLength: 200 } }} />
    <Field label="Intake" name="intake" defaultValue={item?.intake ?? ''} required
      slotProps={{ htmlInput: { maxLength: 40 } }} />
  </FormDialog>;
}

export function Admissions() {
  const canWrite = useCan('admissions.write');
  const { access } = useWorkspace();
  const [q, setQ] = useState('');
  const [status, setStatus] = useState('');
  const [institution, setInstitution] = useState('');
  const [offset, setOffset] = useState(0);
  const [create, setCreate] = useState(false);
  const institutions = useInstitutions(access?.scope_kind === 'group');
  const cases = useGroupQuery<Page<Application>>(`/admissions${params({ q, status, institution, offset })}`);
  return <>
    <PageHeading title="Admissions" description="Track applications from draft through student enrolment.">
      {canWrite && <Button variant="contained" startIcon={<Add />} onClick={() => setCreate(true)}>New application</Button>}
    </PageHeading>
    <section className="panel">
      <div className="filters">
        <SearchField label="Search applicant names" value={q} onChange={(value) => { setQ(value); setOffset(0); }} />
        <SelectField label="Status" placeholder="All statuses" value={status}
          options={pipeline.map(([id, name]) => ({ id, name }))} onChange={(event) => { setStatus(event.target.value); setOffset(0); }} />
        {access?.scope_kind === 'group' && <SelectField label="Institution" placeholder="All institutions" options={institutions.data ?? []}
          value={institution} onChange={(event) => { setInstitution(event.target.value); setOffset(0); }} />}
      </div>
      <QueryView query={cases}>{(page) => <>
        {page.items.length ? <div className="table-wrap"><table>
          <thead><tr><th>Applicant</th><th>Institution</th><th>Intake</th><th>Created</th><th>Status</th></tr></thead>
          <tbody>{page.items.map((item) => <tr key={item.id}>
            <td><Link className="table-link" to={`/admissions/${item.id}`}>{item.applicant_name}</Link></td>
            <td>{item.institution_name}</td><td>{item.intake}</td><td>{formatDate(item.created_at)}</td><td><StatusPill status={item.status} /></td>
          </tr>)}</tbody></table></div> : <Empty title="No applications found" />}
        <Pagination offset={offset} hasMore={page.has_more} onChange={setOffset} />
      </>}</QueryView>
    </section>
    {create && <ApplicationForm close={() => setCreate(false)} />}
  </>;
}

const actions = {
  submit: { label: 'Submit for approval', text: 'Send this draft to the admissions review workflow?' },
  offer: { label: 'Record offer', text: 'Confirm that an offer has been issued to this applicant.' },
  accept: { label: 'Record acceptance', text: 'Confirm that the applicant has accepted the offer.' },
  withdraw: { label: 'Withdraw application', text: 'Withdraw this application from the intake?' },
  enroll: { label: 'Enrol student', text: 'Assign the student’s unique registration number.' },
} as const;
type Action = keyof typeof actions;

function transitions(status: string, canSubmit: boolean): Action[] {
  if (status === 'draft') return canSubmit ? ['submit', 'withdraw'] : ['withdraw'];
  if (status === 'approved') return ['offer', 'withdraw'];
  if (status === 'offered') return ['accept', 'withdraw'];
  if (status === 'accepted') return ['enroll', 'withdraw'];
  return [];
}

function PlacementField({ institution }: { institution: string }) {
  const [q, setQ] = useState('');
  const sections = useGroupQuery<Named[]>(`/admissions/section-choices${params({ institution, q })}`);
  return <>
    <SearchField label="Find a section by name, year or program" value={q} onChange={setQ} />
    <SelectField name="initial_section_id" label="Initial section" options={sections.data ?? []}
      placeholder="Unassigned" helperText={sections.isError ? 'The section list could not be loaded.' :
        'Optional. Only active sections in this institution are available.'} />
  </>;
}

export function ApplicationRecord() {
  const { applicationId } = useParams();
  const canWrite = useCan('admissions.write');
  const canSubmit = useCan('approval.submit');
  const canReadApproval = useCan('approval.read');
  const canReadStudents = useCan('student.read');
  const record = useGroupQuery<Application>(`/admissions/${applicationId}`);
  const write = useGroupWrite();
  const [action, setAction] = useState<Action | 'edit'>();
  return <QueryView query={record}>{(item) => <>
    <Button component={Link} to="/admissions" startIcon={<ArrowBack />} className="back-link">Back to admissions</Button>
    <PageHeading title={item.applicant_name} description={item.institution_name}><StatusPill status={item.status} /></PageHeading>
    <section className="panel detail-panel">
      <h2>Application details</h2>
      <dl className="record-details">
        <dt>Email</dt><dd>{item.email}</dd><dt>Intake</dt><dd>{item.intake}</dd>
        <dt>Created</dt><dd>{formatDate(item.created_at)}</dd><dt>Reference</dt><dd>{item.id.slice(0, 8).toUpperCase()}</dd>
      </dl>
      {item.approval_id && canReadApproval && <Button component={Link} to={`/approvals/${item.approval_id}`}>Open approval record</Button>}
      {item.status === 'enrolled' && canReadStudents && <Button component={Link} to={`/students${params({ q: item.applicant_name })}`}>Find the student record</Button>}
      {canWrite && <div className="row-actions">
        {item.status === 'draft' && <Button variant="outlined" onClick={() => setAction('edit')}>Edit draft</Button>}
        {transitions(item.status, canSubmit).map((name) => <Button key={name} onClick={() => setAction(name)}
          variant={name === 'withdraw' ? 'outlined' : 'contained'}>{actions[name].label}</Button>)}
      </div>}
    </section>
    {action === 'edit' && <ApplicationForm item={item} close={() => setAction(undefined)} />}
    {action && action !== 'edit' && <FormDialog title={actions[action].label} submitLabel="Confirm" close={() => setAction(undefined)}
      submit={(form) => action === 'enroll' ? write(`/admissions/${item.id}/enrollment`, 'POST', {
        registration_number: formText(form, 'registration_number'), version: item.version,
        initial_section_id: formText(form, 'initial_section_id') || null,
      }) : write(`/admissions/${item.id}/transitions`, 'POST', { action, version: item.version })}>
      <p>{actions[action].text}</p>
      {action === 'enroll' && <>
        <Field label="Registration number" name="registration_number" required
          slotProps={{ htmlInput: { minLength: 3, maxLength: 40 } }} />
        <PlacementField institution={item.institution_id} />
      </>}
    </FormDialog>}
  </>}</QueryView>;
}

export function Students({ initialSearch }: { initialSearch: string }) {
  const { access } = useWorkspace();
  const canReadHistory = useCan('progression.read');
  const canReadStanding = useCan('student.standing.read');
  const canReadProfile = useCan('student.profile.read');
  const canReadAcademicHistory = useCan('student.history.read');
  const canReadGraduation = useCan('graduation.read');
  const canReadCards = useCan('student.card.read');
  const canReadPlacement = useCan('student.placement.read');
  const hasActions = canReadHistory || canReadStanding || canReadProfile || canReadAcademicHistory || canReadGraduation || canReadCards || canReadPlacement;
  const [q, setQ] = useState(initialSearch);
  const [institution, setInstitution] = useState('');
  const [standing, setStanding] = useState('');
  const [offset, setOffset] = useState(0);
  const institutions = useInstitutions(access?.scope_kind === 'group');
  const records = useGroupQuery<Page<Student>>(`/students${params({ q, institution, standing, offset })}`);
  return <>
    <PageHeading title="Student records" description="Find students registered through the admissions workflow." />
    <section className="panel">
      <div className="filters">
        <SearchField label="Search students or registration numbers" value={q} onChange={(value) => { setQ(value); setOffset(0); }} />
        {access?.scope_kind === 'group' && <SelectField label="Institution" placeholder="All institutions" options={institutions.data ?? []}
          value={institution} onChange={(event) => { setInstitution(event.target.value); setOffset(0); }} />}
        <SelectField label="Academic standing" placeholder="All standings" options={standings} value={standing}
          onChange={(event) => { setStanding(event.target.value); setOffset(0); }} />
      </div>
      <QueryView query={records}>{(data) => <>
        {data.items.length ? <div className="table-wrap"><table>
          <thead><tr><th>Registration number</th><th>Student</th><th>Institution</th><th>Intake</th><th>Current section</th><th>Standing</th><th>Enrolled</th>
            {hasActions && <th>Actions</th>}</tr></thead>
          <tbody>{data.items.map((item) => <tr key={item.id}>
            <td><strong>{item.registration_number}</strong></td><td>{item.name}</td>
            <td>{item.institution_name}</td><td>{item.intake}</td><td>{item.current_section_name ?? 'Unassigned'}</td>
            <td><StatusPill status={item.academic_standing} /></td><td>{formatDate(item.enrolled_at)}</td>
            {hasActions && <td>
              {canReadProfile && <Button component={Link} to={`/students/${item.id}/profile`} size="small">View profile</Button>}
              {canReadAcademicHistory && <Button component={Link} to={`/students/${item.id}/academic-history`} size="small">Academic history</Button>}
              {canReadHistory && <Button component={Link} to={`/progression/students/${item.id}`} size="small">Placement history</Button>}
              {canReadStanding && <Button component={Link} to={`/students/${item.id}/standing`} size="small">View standing</Button>}
              {canReadGraduation && <Button component={Link} to={`/students/${item.id}/graduation`} size="small">Graduation</Button>}
              {canReadCards && <Button component={Link} to={`/students/${item.id}/id-cards`} size="small">ID cards</Button>}
              {canReadPlacement && <Button component={Link} to={`/students/${item.id}/placement`} size="small">Manage placement</Button>}
            </td>}
          </tr>)}</tbody>
        </table></div> : <Empty title="No student records found" />}
        <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
      </>}</QueryView>
    </section>
  </>;
}

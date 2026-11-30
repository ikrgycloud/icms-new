import { useState } from 'react';
import { Button, IconButton, Tooltip } from '@mui/material';
import Add from '@mui/icons-material/Add';
import DeleteOutline from '@mui/icons-material/DeleteOutline';
import ArrowBack from '@mui/icons-material/ArrowBack';
import { Link, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite, useInstitutions, useWorkspace } from '../app/workspace';
import {
  Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SearchField, SelectField, StatusPill, formatDate, formText,
} from '../components/ui';
import { params } from '../services/api';
import type { Approval, ApprovalDetail, DecisionAction, Named, Page, Stage, Template } from '../services/types';
import { markLabel } from './teaching/model';

const inboxStatuses = ['pending', 'approved', 'returned', 'rejected', 'cancelled'];
const decisionLabels: Record<DecisionAction, string> = {
  approve: 'Approve', return: 'Return for correction', reject: 'Reject', cancel: 'Cancel request',
};

export function InstitutionField({ name = 'institution_id', label = 'Institution' }: { name?: string; label?: string }) {
  const [q, setQ] = useState('');
  const institutions = useInstitutions(true, q);
  return <>
    <SearchField label="Find an institution" value={q} onChange={setQ} />
    <SelectField label={label} name={name} options={institutions.data ?? []} required
      helperText={institutions.isError ? 'Institutions could not be loaded.' : undefined} />
  </>;
}

function TemplateEditor({ template, close }: { template: Template | null; close: () => void }) {
  const write = useGroupWrite();
  const roles = useGroupQuery<Named[]>('/approvals/templates/decision-roles');
  const initialStages = template?.stages ?? [{ label: '', role_id: null }];
  const [stages, setStages] = useState(initialStages.map((stage, index) => ({ ...stage, rowId: index })));
  const [nextId, setNextId] = useState(stages.length);
  function change(index: number, change: Partial<Stage>) {
    setStages(stages.map((stage, position) => position === index ? { ...stage, ...change } : stage));
  }
  return <FormDialog title={template ? `Revise ${template.name}` : 'Publish an approval template'} close={close}
    submitLabel="Publish template" submit={(form) => write('/approvals/templates', 'POST', {
      name: formText(form, 'name'), key: template?.key ?? formText(form, 'key'),
      expected_version: template?.version ?? 0,
      stages: stages.map(({ label, role_id }) => ({ label, role_id })),
    })}>
    <Field name="name" label="Template name" defaultValue={template?.name ?? ''} required
      slotProps={{ htmlInput: { maxLength: 160 } }} />
    {!template && <Field name="key" label="Template key" required
      helperText="Use the workflow template key from the administration manual."
      slotProps={{ htmlInput: { maxLength: 60, pattern: '[a-z][a-z0-9\\-]*' } }} />}
    <fieldset className="stage-fields"><legend>Sequential stages</legend>
      {stages.map((stage, index) => <div key={stage.rowId} className="stage-fields-row">
        <Field label={`Stage ${index + 1} name`} value={stage.label} required
          onChange={(event) => change(index, { label: event.target.value })} slotProps={{ htmlInput: { maxLength: 80 } }} />
        <SelectField label="Approver role" options={roles.data ?? []} value={stage.role_id ?? ''}
          placeholder="Any eligible role" onChange={(event) => change(index, { role_id: event.target.value || null })} />
        {stages.length > 1 && <Tooltip title="Remove stage"><IconButton aria-label={`Remove stage ${index + 1}`}
          onClick={() => setStages(stages.filter((_, position) => position !== index))}><DeleteOutline /></IconButton></Tooltip>}
      </div>)}
      {roles.isError && <span role="alert">Approver roles could not be loaded.</span>}
      <Button startIcon={<Add />} disabled={stages.length >= 8} onClick={() => {
        setStages([...stages, { rowId: nextId, label: '', role_id: null }]); setNextId(nextId + 1);
      }}>Add a stage</Button>
    </fieldset>
  </FormDialog>;
}

function TemplateRegistry({ edit }: { edit: (template: Template) => void }) {
  const templates = useGroupQuery<Template[]>('/approvals/templates');
  return <QueryView query={templates}>{(rows) => rows.length ? <div className="table-wrap"><table>
    <thead><tr><th>Template</th><th>Version</th><th>Stages</th><th>Actions</th></tr></thead>
    <tbody>{rows.map((row) => <tr key={row.id}>
      <td><strong>{row.name}</strong><small className="table-subtitle">{row.key}</small></td>
      <td>{row.version}</td><td>{row.stages.map((stage) => stage.label).join(' → ')}</td>
      <td><Button size="small" onClick={() => edit(row)}>Revise</Button></td>
    </tr>)}</tbody>
  </table></div> : <Empty title="No approval templates yet" message="Publish a template to define the order of review." />}</QueryView>;
}

function NewRequest({ close }: { close: () => void }) {
  const write = useGroupWrite();
  const templates = useGroupQuery<Template[]>('/approvals/templates');
  return <FormDialog title="Submit an approval request" close={close} submitLabel="Submit request"
    submit={(values) => write('/approvals', 'POST', {
      title: formText(values, 'title'), institution_id: formText(values, 'institution_id'),
      template_key: formText(values, 'template'),
    })}>
    <Field name="title" label="Request title" required slotProps={{ htmlInput: { maxLength: 160 } }} />
    <InstitutionField />
    <SelectField name="template" label="Approval template" required
      options={(templates.data ?? []).filter((item) => !['admissions', 'attendance-correction', 'assessment-results', 'course-completion', 'academic-rollover', 'rollover-reversal', 'student-standing', 'graduation', 'section-placement'].includes(item.key))
        .map((item) => ({ id: item.key, name: item.name }))} helperText={templates.isError ? 'Templates could not be loaded.' : undefined} />
  </FormDialog>;
}

export function Approvals() {
  const { access } = useWorkspace();
  const configure = useCan('approval.configure') && access?.scope_kind === 'group';
  const canSubmit = useCan('approval.submit');
  const [tab, setTab] = useState('inbox');
  const [q, setQ] = useState('');
  const [status, setStatus] = useState('');
  const [institution, setInstitution] = useState('');
  const [offset, setOffset] = useState(0);
  const [newRequest, setNewRequest] = useState(false);
  const [template, setTemplate] = useState<Template | null | undefined>();
  const institutions = useInstitutions(access?.scope_kind === 'group');
  const requests = useGroupQuery<Page<Approval>>(`/approvals${params({ q, status, institution, offset })}`, tab === 'inbox');
  return <>
    <PageHeading title="Approvals" description="Review submissions and track decisions across your scope.">
      {tab === 'inbox' && canSubmit && <Button variant="contained" startIcon={<Add />} onClick={() => setNewRequest(true)}>New request</Button>}
      {tab === 'templates' && configure && <Button variant="contained" startIcon={<Add />} onClick={() => setTemplate(null)}>New template</Button>}
    </PageHeading>
    <section className="panel">
      {configure && <div className="tabs" aria-label="Approval views">
        <Button aria-pressed={tab === 'inbox'} onClick={() => setTab('inbox')}>Inbox</Button>
        <Button aria-pressed={tab === 'templates'} onClick={() => setTab('templates')}>Templates</Button>
      </div>}
      {tab === 'inbox' ? <>
        <div className="filters">
          <SearchField label="Search request titles" value={q} onChange={(value) => { setQ(value); setOffset(0); }} />
          <SelectField label="Status" placeholder="All statuses" value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}
            options={inboxStatuses.map((status) => ({ id: status, name: status[0].toUpperCase() + status.slice(1) }))} />
          {access?.scope_kind === 'group' && <SelectField label="Institution" placeholder="All institutions"
            value={institution} onChange={(event) => { setInstitution(event.target.value); setOffset(0); }} options={institutions.data ?? []} />}
        </div>
        <QueryView query={requests}>{(data) => <>
          {data.items.length ? <div className="table-wrap"><table>
            <thead><tr><th>Request</th><th>Institution</th><th>Stage</th><th>Submitted</th><th>Status</th></tr></thead>
            <tbody>{data.items.map((item) => <tr key={item.id}>
              <td><Link className="table-link" to={`/approvals/${item.id}`}>{item.title}</Link>
                <small className="table-subtitle">{item.template.name}</small></td>
              <td>{item.institution_name}</td><td>{item.current_stage}</td>
              <td>{formatDate(item.submitted_at)}</td><td><StatusPill status={item.status} /></td>
            </tr>)}</tbody></table></div> : <Empty title="No approval requests found" />}
          <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
        </>}</QueryView>
      </> : <TemplateRegistry edit={setTemplate} />}
    </section>
    {newRequest && <NewRequest close={() => setNewRequest(false)} />}
    {template !== undefined && <TemplateEditor template={template} close={() => setTemplate(undefined)} />}
  </>;
}

export function ApprovalRecord() {
  const { requestId } = useParams();
  const record = useGroupQuery<ApprovalDetail>(`/approvals/${requestId}`);
  const write = useGroupWrite();
  const [decision, setDecision] = useState<DecisionAction>();
  return <QueryView query={record}>{(request) => <>
    <Button component={Link} to="/approvals" startIcon={<ArrowBack />} className="back-link">Back to approvals</Button>
    <PageHeading title={request.title} description={request.institution_name}>
      <StatusPill status={request.status} />
    </PageHeading>
    <div className="detail-grid">
      <section className="panel detail-panel">
        <h2>Approval stages</h2>
        <ol className="stages">{request.template.stages.map((stage, index) => <li key={index}>
          <span>{stage.label}</span>
          {index === request.stage && request.status === 'pending' && <StatusPill status="pending" />}
        </li>)}</ol>
        <p className="muted">Template version {request.template.version} · submitted {formatDate(request.submitted_at)}</p>
        {request.application_id && <Button component={Link} to={`/admissions/${request.application_id}`}>Open application</Button>}
        {request.attendance_correction && <CorrectionDetails correction={request.attendance_correction} />}
        {request.assessment_review && <div>
          <h3>{request.assessment_review.title}</h3>
          <p>{request.assessment_review.course_code} · {request.assessment_review.course_name}</p>
          <p className="muted">Assessment version {request.assessment_review.submitted_version} submitted</p>
          <Button component={Link} to={`/assessments/${request.assessment_review.assessment_id}`}>View assessment</Button>
        </div>}
        {request.course_review && <div>
          <h3>{request.course_review.course_code} · {request.course_review.course_name}</h3>
          <p>Course results for {request.course_review.roster_count} students</p>
          <Button component={Link} to={`/course-results/${request.course_review.batch_id}`}>View course results</Button>
        </div>}
        {request.rollover_review && <div>
          <h3>{request.rollover_review.source_name} → {request.rollover_review.target_name}</h3>
          <p>{request.rollover_review.student_count} students in the reviewed roster</p>
          {request.rollover_review.reversal_reason && <p>{request.rollover_review.reversal_reason}</p>}
          <Button component={Link} to={`/progression/rollovers/${request.rollover_review.rollover_id}`}>View rollover</Button>
        </div>}
        {request.standing_review && <div>
          <h3>{request.standing_review.registration_number}</h3>
          <p><StatusPill status={request.standing_review.previous_status} /> → <StatusPill status={request.standing_review.target_status} /></p>
          <p>{request.standing_review.reason}</p>
          <Button component={Link} to={`/students/${request.standing_review.student_id}/standing`}>View academic standing</Button>
        </div>}
        {request.graduation_review && <div>
          <h3>{request.graduation_review.credential}</h3>
          <p>{request.graduation_review.registration_number} · {formatDate(request.graduation_review.award_date)}</p>
          <p>{request.graduation_review.earned_credits} earned credits · {request.graduation_review.minimum_credits} required</p>
          <Button component={Link} to={`/students/${request.graduation_review.student_id}/graduation`}>View graduation record</Button>
        </div>}
        {request.placement_review && <div>
          <h3>{request.placement_review.registration_number}</h3>
          <p>{request.placement_review.source_name ?? 'Unassigned'} → {request.placement_review.target_name}</p>
          {request.placement_review.readmission_id && <p>Readmission placement</p>}
          <p>{request.placement_review.reason}</p>
          <Button component={Link} to={`/students/${request.placement_review.student_id}/placement`}>View section placement</Button>
        </div>}
        {request.actions.length > 0 && <div className="row-actions">
          {request.actions.map((action) => <Button key={action} variant={action === 'approve' ? 'contained' : 'outlined'}
            color={action === 'reject' ? 'error' : 'primary'} onClick={() => setDecision(action)}>{decisionLabel(request, action)}</Button>)}
        </div>}
      </section>
      <section className="panel detail-panel">
        <h2>Decision history</h2>
        {!request.history.length ? <Empty title="No decisions recorded" /> :
          <ul className="history-list">{request.history.map((entry) => <li key={entry.stage}>
            <strong>{decisionLabels[entry.action]} · {entry.role}</strong>
            <small>{formatDate(entry.occurred_at)} · {request.template.stages[entry.stage].label}</small>
            <p>{entry.reason}</p>
          </li>)}</ul>}
      </section>
    </div>
    {decision && <FormDialog title={decisionLabel(request, decision)} close={() => setDecision(undefined)} submitLabel="Record decision"
      submit={(values) => write(`/approvals/${request.id}/decisions`, 'POST', {
        action: decision, reason: formText(values, 'reason'), version: request.version,
      })}>
      <Field label="Reason for decision" name="reason" multiline minRows={3} required
        slotProps={{ htmlInput: { maxLength: 600 } }} />
    </FormDialog>}
  </>}</QueryView>;
}

function decisionLabel(request: ApprovalDetail, action: DecisionAction) {
  if (request.assessment_review && action === 'approve') return request.stage === 0 ? 'Verify marks' : 'Approve results';
  if (request.course_review && action === 'approve') return 'Approve course results';
  if (request.rollover_review && action === 'approve') return request.rollover_review.reversal_reason ? 'Approve reversal' : 'Approve rollover';
  if (request.standing_review && action === 'approve') return 'Approve standing change';
  if (request.graduation_review && action === 'approve') return 'Approve graduation';
  if (request.placement_review && action === 'approve') return 'Approve section change';
  return decisionLabels[action];
}

function CorrectionDetails({ correction }: { correction: NonNullable<ApprovalDetail['attendance_correction']> }) {
  return <div>
    <h3>Requested attendance correction</h3>
    <p>{correction.student_name} · {correction.registration_number}</p>
    <p>{correction.course_code} · {formatDate(correction.session_date)}</p>
    <p>{markLabel(correction.previous_mark)} → {markLabel(correction.requested_mark)}</p>
    <p>{correction.reason}</p>
  </div>;
}

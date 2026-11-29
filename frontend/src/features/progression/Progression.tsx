import { useState } from 'react';
import { Alert, Button, Checkbox, FormControlLabel } from '@mui/material';
import { Link, useNavigate } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite, useWorkspace } from '../../app/workspace';
import { Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SearchField, SelectField, StatusPill, formText, formatDate } from '../../components/ui';
import { explain, params } from '../../services/api';
import type { Page } from '../../services/types';
import { AcademicPicker } from '../teaching/AcademicPicker';
import type { AcademicChoice } from '../teaching/model';
import { Cohort } from './Cohort';
import type { Candidate, Capacity, Destination, Plan, Policy, Preview, Rollover } from './model';

function SectionCapacity({ base, canManage }: { base: string; canManage: boolean }) {
  const capacity = useGroupQuery<Capacity>(`${base}/capacity`);
  const [editing, setEditing] = useState<Capacity>();
  const write = useGroupWrite();
  return <section className="panel" aria-labelledby="section-capacity-heading">
    <QueryView query={capacity}>{(data) => <div className="panel-heading">
      <div><h2 id="section-capacity-heading">Section capacity</h2>
        <p>{data.allocated} assigned · {data.capacity === null ? 'Unlimited capacity' : `${data.capacity} seats · ${data.available} available`}</p>
      </div>
      {canManage && <Button onClick={() => setEditing(data)}>Set capacity</Button>}
    </div>}</QueryView>
    {editing && <FormDialog title="Set section capacity" submitLabel="Save capacity" close={() => setEditing(undefined)}
      submit={(form) => {
        const value = formText(form, 'capacity');
        return write(`${base}/capacity`, 'PUT', { version: editing.version, capacity: value === '' ? null : Number(value) });
      }}>
      <Field label="Maximum assigned students" name="capacity" type="number" defaultValue={editing.capacity ?? ''}
        slotProps={{ htmlInput: { min: 1, max: 2147483647, step: 1 } }} helperText="Leave blank for unlimited capacity." />
    </FormDialog>}
  </section>;
}

function PolicyForm({ base, policy, close }: { base: string; policy: Policy | null; close: () => void }) {
  const write = useGroupWrite();
  return <FormDialog title="Configure progression policy" submitLabel="Save policy" close={close}
    submit={(values) => write(`${base}/policy`, 'PUT', {
      version: policy?.version ?? 0, minimum_credits: formText(values, 'minimum_credits'),
      credit_window: formText(values, 'credit_window'), maximum_backlogs: Number(formText(values, 'maximum_backlogs')),
      minimum_result_percent: formText(values, 'minimum_result_percent') || null,
      require_attendance: values.has('require_attendance'), allow_exceptions: values.has('allow_exceptions'),
    })}>
    <Field label="Minimum earned credits" name="minimum_credits" type="number" required
      defaultValue={policy?.minimum_credits ?? ''} slotProps={{ htmlInput: { min: 0, max: '999999.99', step: '0.01' } }} />
    <SelectField label="Credit window" name="credit_window" required defaultValue={policy?.credit_window ?? 'term'}
      options={[{ id: 'term', name: 'Source term' }, { id: 'cumulative', name: 'All completed terms in this regulation' }]} />
    <Field label="Maximum failed courses" name="maximum_backlogs" type="number" required
      defaultValue={policy?.maximum_backlogs ?? '0'} slotProps={{ htmlInput: { min: 0, max: 5000, step: 1 } }} />
    <Field label="Minimum published result percentage" name="minimum_result_percent" type="number"
      defaultValue={policy?.minimum_result_percent ?? ''}
      slotProps={{ htmlInput: { min: 0, max: 100, step: '0.01' } }} helperText="Optional. Applies to each course in the source section." />
    <FormControlLabel control={<Checkbox name="require_attendance" defaultChecked={policy?.require_attendance ?? false} />}
      label="Require offering attendance eligibility" />
    <FormControlLabel control={<Checkbox name="allow_exceptions" defaultChecked={policy?.allow_exceptions ?? false} />}
      label="Allow exceptions with independent approval" />
  </FormDialog>;
}

function DestinationForm({ base, close, prepared }: { base: string; close: () => void; prepared: (plan: Plan, preview: Preview) => void }) {
  const [q, setQ] = useState('');
  const [target, setTarget] = useState('');
  const destinations = useGroupQuery<Destination[]>(`${base}/destinations${params({ q })}`);
  const write = useGroupWrite();
  return <FormDialog title="Preview academic rollover" submitLabel="Calculate eligibility" close={close}
    submit={async () => {
      if (!target) throw new Error('Choose a destination section.');
      const plan = { target_section_id: target, exceptions: [] };
      prepared(plan, await write<Preview>(`${base}/preview`, 'POST', plan));
    }}>
    <SearchField label="Find a destination section" value={q} onChange={(value) => { setQ(value); setTarget(''); }} />
    <QueryView query={destinations}>{(items) => <SelectField label="Destination section" value={target} required
      options={items.filter(({ active }) => active)} onChange={(event) => setTarget(event.target.value)}
      helperText="Choose an active section in a later term of this regulation." />}</QueryView>
  </FormDialog>;
}

function PreparedRollover({ base, initialPlan, initialPreview, close }: {
  base: string; initialPlan: Plan; initialPreview: Preview; close: () => void;
}) {
  const [plan, setPlan] = useState(initialPlan);
  const [preview, setPreview] = useState(initialPreview);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [exception, setException] = useState<Candidate>();
  const [confirm, setConfirm] = useState(false);
  const canOverride = useCan('progression.override');
  const canSubmit = useCan('approval.submit');
  const { access } = useWorkspace();
  const institutions = access?.scope_kind === 'institution' || access?.scope_kind === 'group';
  const write = useGroupWrite();
  const navigate = useNavigate();
  const requiredSeats = preview.summary.eligible + preview.summary.exception;
  const availableSeats = preview.destination_capacity.available;
  const enoughSeats = availableSeats === null || requiredSeats <= availableSeats;

  async function page(next: number) {
    setLoading(true);
    setError('');
    try {
      const result = await write<Preview>(`${base}/preview?offset=${next}`, 'POST', plan);
      if (result.preview_token !== preview.preview_token) throw new Error('The roster changed. Calculate a new preview.');
      setPreview(result);
      setOffset(next);
    } catch (reason) {
      setError(explain(reason));
    } finally {
      setLoading(false);
    }
  }

  async function reviseException(candidate: Candidate, reason: string) {
    const exceptions = plan.exceptions.filter((entry) => entry.student_id !== candidate.id);
    if (reason) exceptions.push({ student_id: candidate.id, reason });
    const updated = { ...plan, exceptions };
    const result = await write<Preview>(`${base}/preview?offset=${offset}`, 'POST', updated);
    setPlan(updated);
    setPreview(result);
    setError('');
  }

  return <section className="panel">
    <div className="panel-heading">
      <div><h2>{preview.transition === 'year' ? 'Year advancement preview' : 'Semester advancement preview'}</h2>
        <p>Policy version {preview.policy.version} · Held students remain in the source section.</p></div>
      <div className="row-actions">
        <Button onClick={close}>Close preview</Button>
        {canSubmit && institutions && <Button variant="contained"
          disabled={loading || Boolean(error) || requiredSeats === 0 || !enoughSeats}
          onClick={() => setConfirm(true)}>Submit rollover</Button>}
      </div>
    </div>
    {error && <Alert severity="warning">{error}</Alert>}
    {!enoughSeats && <Alert severity="warning">Only {availableSeats} destination seats are available for {requiredSeats} students.</Alert>}
    <Cohort rows={preview.items} summary={preview.summary} selectException={
      canOverride && preview.policy.allow_exceptions && !loading ? setException : undefined
    } />
    {!loading && <Pagination offset={offset} hasMore={preview.has_more} onChange={(next) => void page(next)} />}
    {exception && <FormDialog title={`Progression exception · ${exception.registration_number}`} close={() => setException(undefined)}
      submitLabel="Preview exception" submit={(values) => reviseException(exception, formText(values, 'reason'))}>
      <Field name="reason" label="Exception reason" defaultValue={exception.exception_reason ?? ''} required multiline minRows={3}
        slotProps={{ htmlInput: { maxLength: 600 } }} />
      {exception.exception_reason && <Button onClick={() => void reviseException(exception, '').then(() => setException(undefined)).catch((reason) => setError(explain(reason)))}>
        Remove exception
      </Button>}
    </FormDialog>}
    {confirm && <FormDialog title="Submit rollover for review" submitLabel="Send to reviewer" close={() => setConfirm(false)}
      submit={async () => {
        const run = await write<Rollover>(`${base}/rollovers`, 'POST', { ...plan, preview_token: preview.preview_token });
        navigate(`/progression/rollovers/${run.id}`);
      }}>
      <p>The reviewer will see the current eligibility snapshot and exception reasons.</p>
    </FormDialog>}
  </section>;
}

function SectionProgression({ section }: { section: AcademicChoice }) {
  const base = `/progression/sections/${section.id}`;
  const policy = useGroupQuery<Policy | null>(`${base}/policy`);
  const canManage = useCan('progression.manage') && section.active;
  const [editing, setEditing] = useState<{ policy: Policy | null }>();
  const [preparing, setPreparing] = useState(false);
  const [draft, setDraft] = useState<{ plan: Plan; preview: Preview }>();
  const [offset, setOffset] = useState(0);
  const runs = useGroupQuery<Page<Rollover>>(`${base}/rollovers?offset=${offset}`);
  return <>
    <SectionCapacity base={base} canManage={canManage} />
    <section className="panel">
      <QueryView query={policy}>{(data) => <div className="panel-heading">
        <div><h2>Progression policy</h2>
          <p>{data ? `Version ${data.version} · Minimum ${data.minimum_credits} credits · Up to ${data.maximum_backlogs} failed courses` : 'Configure the policy for this regulation.'}</p></div>
        {canManage && <div className="row-actions">
          <Button onClick={() => setEditing({ policy: data })}>Configure policy</Button>
          {data && <Button variant="contained" onClick={() => setPreparing(true)}>Preview rollover</Button>}
        </div>}
      </div>}</QueryView>
      {editing && <PolicyForm base={base} policy={editing.policy} close={() => setEditing(undefined)} />}
      {preparing && <DestinationForm base={base} close={() => setPreparing(false)}
        prepared={(plan, preview) => setDraft({ plan, preview })} />}
    </section>
    {draft && <PreparedRollover key={draft.preview.preview_token} base={base} initialPlan={draft.plan}
      initialPreview={draft.preview} close={() => setDraft(undefined)} />}
    <section className="panel">
      <div className="panel-heading"><h2>Rollover history</h2></div>
      <QueryView query={runs}>{(data) => <>
        {data.items.length ? <div className="table-wrap"><table>
          <thead><tr><th>Destination</th><th>Submitted</th><th>Status</th></tr></thead>
          <tbody>{data.items.map((run) => <tr key={run.id}>
            <td><Link className="table-link" to={`/progression/rollovers/${run.id}`}>{run.target_name}</Link></td>
            <td>{formatDate(run.submitted_at)}</td><td><StatusPill status={run.status} /></td>
          </tr>)}</tbody>
        </table></div> : <Empty title="No submitted rollovers for this section" />}
        <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
      </>}</QueryView>
    </section>
  </>;
}

export function Progression() {
  const [source, setSource] = useState<AcademicChoice | null>(null);
  return <>
    <PageHeading title="Academic progression" description="Plan and apply reviewed semester or year rollovers." />
    <section className="panel"><AcademicPicker kind="section" endpoint="/progression/sections" label="Source section"
      selected={source} select={setSource} /></section>
    {source ? <SectionProgression key={source.id} section={source} /> : <Empty title="Choose a source section" />}
  </>;
}

import { useState } from 'react';
import { Alert, Button, Checkbox, FormControlLabel } from '@mui/material';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite, useWorkspace } from '../../app/workspace';
import { Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SelectField, StatusPill, formText, formatDate } from '../../components/ui';
import { explain } from '../../services/api';
import type { Page } from '../../services/types';
import type { Offering } from '../teaching/model';
import type { Assessment } from './model';
import type { CourseResultBatch, CourseResultPolicy, CourseResultPreview, CourseResultReport, CourseResultRow } from './courseModel';

function ResultTable({ rows, published, summary }: {
  rows: CourseResultRow[]; published?: boolean; summary: CourseResultPreview['summary'];
}) {
  return <>
    <div className="filters">
      <span>Students {summary.students}</span><span>Passed {summary.passed}</span>
      <span>Failed {summary.failed}</span><span>Incomplete {summary.incomplete}</span>
    </div>
    {rows.length ? <div className="table-wrap"><table>
      <thead><tr><th>Registration number</th><th>Student</th><th>Weighted score</th><th>Outcome</th>
        <th>{published ? 'Earned credits' : 'Proposed credits'}</th></tr></thead>
      <tbody>{rows.map((row) => <tr key={row.id}>
        <td>{row.registration_number}</td><td>{row.name}</td>
        <td>{row.percentage === null ? '—' : `${row.percentage}%`}</td>
        <td><StatusPill status={row.outcome} /></td><td>{row.credits}</td>
      </tr>)}</tbody>
    </table></div> : <Empty title="No students in these results" />}
  </>;
}

function CourseResultForm({ offering, close, prepared }: {
  offering: Offering; close: () => void;
  prepared: (policy: CourseResultPolicy, results: CourseResultPreview) => void;
}) {
  const write = useGroupWrite();
  const [offset, setOffset] = useState(0);
  const [choice, setChoice] = useState('');
  const [selected, setSelected] = useState<Assessment[]>([]);
  const items = useGroupQuery<Page<Assessment>>(`/course-results/offerings/${offering.id}/components?offset=${offset}`);
  return <FormDialog title="Prepare course results" submitLabel="Preview results" close={close}
    submit={async (form) => {
      if (!selected.length) throw new Error('Add at least one published assessment.');
      const policy = {
        components: selected.map((assessment) => ({ assessment_id: assessment.id, weight: formText(form, assessment.id) })),
        pass_percent: formText(form, 'pass_percent'),
        absence_as_zero: form.has('absence_as_zero'),
      };
      const results = await write<CourseResultPreview>(`/course-results/offerings/${offering.id}/preview`, 'POST', policy);
      prepared(policy, results);
    }}>
    <QueryView query={items}>{(data) => {
      const available = data.items.filter((item) => !selected.some(({ id }) => id === item.id));
      const selectedItem = available.find(({ id }) => id === choice);
      return <>
        {!data.items.length && !offset && <p>Publish an assessment for this offering before preparing course results.</p>}
        <SelectField label="Published assessment" value={choice}
          options={available.map(({ id, title }) => ({ id, name: title }))}
          onChange={(event) => setChoice(event.target.value)} />
        <Button size="small" disabled={!selectedItem || selected.length >= 20} onClick={() => {
          if (selectedItem) setSelected([...selected, selectedItem]);
          setChoice('');
        }}>Add component</Button>
        <Pagination offset={offset} hasMore={data.has_more} onChange={(next) => { setOffset(next); setChoice(''); }} />
      </>;
    }}</QueryView>
    {selected.length > 0 && <fieldset className="stage-fields">
      <legend>Assessment weights</legend>
      <p className="muted">The weights must add up to 100%.</p>
      {selected.map((assessment) => <div className="stage-fields-row" key={assessment.id}>
        <Field name={assessment.id} label={`Weight for ${assessment.title}`} type="number" required
          defaultValue={selected.length === 1 ? '100' : undefined}
          slotProps={{ htmlInput: { min: '0.01', max: 100, step: '0.01' } }} />
        <Button size="small" aria-label={`Remove ${assessment.title}`}
          onClick={() => setSelected(selected.filter(({ id }) => id !== assessment.id))}>Remove</Button>
      </div>)}
    </fieldset>}
    <Field name="pass_percent" label="Minimum passing percentage" type="number" required
      slotProps={{ htmlInput: { min: 0, max: 100, step: '0.01' } }} />
    <FormControlLabel control={<Checkbox name="absence_as_zero" />} label="Count recorded absences as zero" />
  </FormDialog>;
}

function ResultPreview({ offering, policy, initial, close }: {
  offering: Offering; policy: CourseResultPolicy; initial: CourseResultPreview; close: () => void;
}) {
  const navigate = useNavigate();
  const write = useGroupWrite();
  const [results, setResults] = useState(initial);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const base = `/course-results/offerings/${offering.id}`;
  async function nextPage(next: number) {
    setLoading(true);
    setError('');
    try {
      const page = await write<CourseResultPreview>(`${base}/preview?offset=${next}`, 'POST', policy);
      if (page.preview_token !== initial.preview_token) throw new Error('The roster changed. Prepare a new preview.');
      setResults(page);
      setOffset(next);
    } catch (reason) {
      setError(explain(reason));
    } finally {
      setLoading(false);
    }
  }
  return <>
    <div className="panel-heading">
      <h2>Course result preview</h2>
      <div className="row-actions">
        <Button onClick={close}>Close preview</Button>
        <Button variant="contained" disabled={loading} onClick={() => setConfirm(true)}>Submit course results</Button>
      </div>
    </div>
    {error && <Alert severity="warning">{error}</Alert>}
    <ResultTable rows={results.items} summary={results.summary} />
    {!loading && <Pagination offset={offset} hasMore={results.has_more} onChange={(next) => void nextPage(next)} />}
    {confirm && <FormDialog title="Submit course results" submitLabel="Send to reviewer" close={() => setConfirm(false)}
      submit={async () => {
        const batch = await write<CourseResultBatch>(`${base}/submit`, 'POST', { ...policy, preview_token: initial.preview_token });
        navigate(`/course-results/${batch.id}`);
      }}><p>The reviewed batch will retain these weights and this course roster.</p></FormDialog>}
  </>;
}

export function CourseResultList({ offering, active }: { offering: Offering; active: boolean }) {
  const canManage = useCan('assessment.manage');
  const canSubmit = useCan('approval.submit');
  const { access } = useWorkspace();
  const prepare = active && canManage && canSubmit && (access?.scope_kind === 'group' || access?.scope_kind === 'institution');
  const [editing, setEditing] = useState(false);
  const [offset, setOffset] = useState(0);
  const [preview, setPreview] = useState<{ policy: CourseResultPolicy; results: CourseResultPreview }>();
  const history = useGroupQuery<Page<CourseResultBatch>>(`/course-results/offerings/${offering.id}?offset=${offset}`);
  return <>
    <QueryView query={history}>{(data) => <>
      <div className="panel-heading">
        <h2>Course results · {offering.course.code}</h2>
        {prepare && !offset && !preview && !['pending', 'approved', 'published'].includes(data.items[0]?.status ?? '') &&
          <Button variant="contained" onClick={() => setEditing(true)}>Prepare course results</Button>}
      </div>
      {data.items.length ? <div className="table-wrap"><table>
        <thead><tr><th>Batch</th><th>Status</th><th>Published</th></tr></thead>
        <tbody>{data.items.map((batch) => <tr key={batch.id}>
          <td><Link className="table-link" to={`/course-results/${batch.id}`}>Results revision {batch.revision}</Link></td>
          <td><StatusPill status={batch.status} /></td><td>{batch.published_at ? formatDate(batch.published_at) : '—'}</td>
        </tr>)}</tbody>
      </table></div> : <Empty title="No course result batches" />}
      <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
    </>}</QueryView>
    {editing && <CourseResultForm offering={offering} close={() => setEditing(false)}
      prepared={(policy, results) => setPreview({ policy, results })} />}
    {preview && <ResultPreview offering={offering} policy={preview.policy} initial={preview.results} close={() => setPreview(undefined)} />}
  </>;
}

export function CourseResultRecord() {
  const { batchId } = useParams();
  const { access } = useWorkspace();
  const canPublish = useCan('assessment.publish');
  const canReview = useCan('approval.read') && (access?.scope_kind === 'group' || access?.scope_kind === 'institution');
  const [offset, setOffset] = useState(0);
  const [publishVersion, setPublishVersion] = useState<number>();
  const base = `/course-results/${batchId}`;
  const report = useGroupQuery<CourseResultReport>(`${base}?offset=${offset}`);
  const write = useGroupWrite();
  return <QueryView query={report}>{({ batch, items, has_more, summary, component_titles }) => <>
    <PageHeading title={batch.status === 'published' ? 'Published course results' : 'Course results'}
      description={`${batch.course_code} · ${batch.course_name} · Revision ${batch.revision}`}>
      <StatusPill status={batch.status} />
      {canReview && <Button component={Link} to={`/approvals/${batch.id}`}>Open course review</Button>}
      {canPublish && batch.status === 'approved' && <Button variant="contained"
        onClick={() => setPublishVersion(batch.approval_version)}>Publish course results</Button>}
    </PageHeading>
    <section className="panel">
      <details className="detail-panel">
        <summary>Course rule · Minimum {batch.policy.pass_percent}%</summary>
        <ul>{batch.policy.components.map((part) => <li key={part.assessment_id}>
          {component_titles[part.assessment_id]} · {part.weight}%
        </li>)}</ul>
        <p>{batch.policy.absence_as_zero ? 'Recorded absences count as zero.' : 'Recorded absences leave results incomplete.'}</p>
      </details>
      <ResultTable rows={items} summary={summary} published={batch.status === 'published'} />
      <Pagination offset={offset} hasMore={has_more} onChange={setOffset} />
    </section>
    {publishVersion !== undefined && <FormDialog title="Publish course results" submitLabel="Award credits and publish"
      close={() => setPublishVersion(undefined)} submit={() => write(`${base}/publish`, 'POST', { version: publishVersion })}>
      <p>Publication awards the listed curriculum credits and locks this result batch.</p>
    </FormDialog>}
  </>}</QueryView>;
}

import { useState } from 'react';
import { Button } from '@mui/material';
import ArrowBack from '@mui/icons-material/ArrowBack';
import { Link, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite, useWorkspace } from '../../app/workspace';
import {
  Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SelectField, StatusPill, formText, formatDate,
} from '../../components/ui';
import { AssessmentForm } from './AssessmentForm';
import type { AssessmentDetail, MarkStatus, MarksPage } from './model';

const markStatuses = [
  { id: 'unmarked', name: 'Unmarked' }, { id: 'scored', name: 'Scored' }, { id: 'absent', name: 'Absent' },
];

function MarksForm({ assessment, page, close }: { assessment: AssessmentDetail; page: MarksPage; close: () => void }) {
  const write = useGroupWrite();
  const [statuses, setStatuses] = useState<Record<string, MarkStatus>>(
    () => Object.fromEntries(page.items.map((row) => [row.id, row.status])),
  );
  return <FormDialog title="Enter assessment marks" submitLabel="Save marks" close={close}
    submit={(values) => write(`/assessments/${assessment.id}/marks`, 'PATCH', {
      version: page.version,
      marks: page.items.map((row) => ({
        student_id: row.id,
        status: statuses[row.id],
        points: statuses[row.id] === 'scored' ? formText(values, `points-${row.id}`) : null,
      })),
    })}>
    <p>Maximum {assessment.max_points} points. Save this page before opening another.</p>
    {page.items.map((row) => <fieldset className="stage-fields assessment-band" key={row.id}>
      <legend>{row.name} · {row.registration_number}</legend>
      <SelectField label={`Mark status for ${row.registration_number}`} value={statuses[row.id]} required
        options={markStatuses} onChange={(event) => setStatuses({ ...statuses, [row.id]: event.target.value as MarkStatus })} />
      {statuses[row.id] === 'scored' && <Field name={`points-${row.id}`}
        label={`Points for ${row.registration_number}`} type="number" defaultValue={row.points ?? ''} required
        slotProps={{ htmlInput: { min: 0, max: assessment.max_points, step: '0.01' } }} />}
    </fieldset>)}
  </FormDialog>;
}

function GradePolicy({ assessment }: { assessment: AssessmentDetail }) {
  return <details className="detail-panel">
    <summary>Grading policy · {assessment.max_points} maximum points</summary>
    <div className="table-wrap"><table>
      <thead><tr><th>Grade</th><th>Minimum percentage</th><th>Outcome</th></tr></thead>
      <tbody>{assessment.grade_bands.map((band) => <tr key={band.minimum_percent}>
        <td>{band.label}</td><td>{band.minimum_percent}%</td><td>{band.passing ? 'Pass' : 'Fail'}</td>
      </tr>)}</tbody>
    </table></div>
  </details>;
}

function AssessmentWorkspace({ assessment }: { assessment: AssessmentDetail }) {
  const canBrowseCourses = useCan('academic.read');
  const canManage = useCan('assessment.manage');
  const canMark = useCan('assessment.mark');
  const canPublish = useCan('assessment.publish');
  const canSubmit = useCan('approval.submit');
  const canReadApprovals = useCan('approval.read');
  const { access } = useWorkspace();
  const approvalScope = access?.scope_kind === 'group' || access?.scope_kind === 'institution';
  const write = useGroupWrite();
  const [offset, setOffset] = useState(0);
  const [dialog, setDialog] = useState<
    | { kind: 'setup'; assessment: AssessmentDetail }
    | { kind: 'marks'; assessment: AssessmentDetail; page: MarksPage }
    | { kind: 'submit' | 'publish'; version: number }
  >();
  const base = `/assessments/${assessment.id}`;
  const page = useGroupQuery<MarksPage>(`${base}/marks?offset=${offset}`);
  const draft = assessment.active && assessment.status === 'draft';
  const markPage = page.data;
  return <>
    {canBrowseCourses && <Button component={Link} to="/teaching" startIcon={<ArrowBack />}>Course delivery</Button>}
    <PageHeading title={assessment.title} description={`${assessment.course_code} · ${assessment.course_name} · ${formatDate(assessment.assessment_date)}`}>
      <StatusPill status={assessment.status} />
      {draft && canManage && <Button variant="outlined" onClick={() => setDialog({ kind: 'setup', assessment })}>Edit assessment</Button>}
    </PageHeading>
    <section className="panel">
      <GradePolicy assessment={assessment} />
      {assessment.review && <div className="panel-heading">
        <span>{assessment.review.status === 'pending' ? `Awaiting ${assessment.review.current_stage.toLowerCase()}` : 'Latest review'}
          {' · '}<StatusPill status={assessment.review.status} /></span>
        {approvalScope && canReadApprovals && <Button component={Link} to={`/approvals/${assessment.review.id}`}>Open result review</Button>}
      </div>}
      {assessment.published_at && <p className="detail-panel">Published {formatDate(assessment.published_at)}</p>}
      <div className="panel-heading">
        <h2>{assessment.status === 'published' ? 'Published results' : 'Marks register'}</h2>
        <div className="row-actions">
          {draft && canMark && <Button variant="outlined" disabled={!markPage?.items.length || markPage.version !== assessment.version}
            onClick={() => { if (markPage) setDialog({ kind: 'marks', assessment, page: markPage }); }}>Enter marks</Button>}
          {draft && canManage && canSubmit && approvalScope && <Button variant="contained"
            disabled={!assessment.roster_frozen || !markPage?.summary.students || markPage.summary.unmarked > 0}
            onClick={() => setDialog({ kind: 'submit', version: assessment.version })}>Submit results</Button>}
          {assessment.status === 'approved' && assessment.active && canPublish &&
            <Button variant="contained" onClick={() => setDialog({ kind: 'publish', version: assessment.version })}>Publish results</Button>}
        </div>
      </div>
      <QueryView query={page}>{(data) => <>
        <div className="filters">
          <span>Students {data.summary.students}</span><span>Passed {data.summary.passed}</span>
          <span>Failed {data.summary.failed}</span><span>Absent {data.summary.absent}</span>
          {assessment.status === 'draft' && <span>Unmarked {data.summary.unmarked}</span>}
        </div>
        {data.items.length ? <div className="table-wrap"><table>
          <thead><tr><th>Registration number</th><th>Student</th><th>Mark status</th><th>Points</th><th>Percentage</th><th>Grade</th><th>Outcome</th></tr></thead>
          <tbody>{data.items.map((row) => <tr key={row.id}>
            <td>{row.registration_number}</td><td>{row.name}</td><td><StatusPill status={row.status} /></td>
            <td>{row.points ?? '—'}</td><td>{row.percentage === null ? '—' : `${row.percentage}%`}</td>
            <td>{row.grade ?? '—'}</td><td>{row.passing === null ? '—' : <StatusPill status={row.passing ? 'passed' : 'failed'} />}</td>
          </tr>)}</tbody>
        </table></div> : <Empty title="The course roster is empty" />}
        <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
      </>}</QueryView>
    </section>
    {dialog?.kind === 'setup' && <AssessmentForm assessment={dialog.assessment} offeringId={assessment.offering_id} close={() => setDialog(undefined)} />}
    {dialog?.kind === 'marks' && <MarksForm assessment={dialog.assessment} page={dialog.page} close={() => setDialog(undefined)} />}
    {(dialog?.kind === 'submit' || dialog?.kind === 'publish') && <FormDialog
      title={dialog.kind === 'submit' ? 'Submit results for review' : 'Publish assessment results'}
      submitLabel={dialog.kind === 'submit' ? 'Submit for review' : 'Confirm publication'}
      close={() => setDialog(undefined)}
      submit={() => write(`${base}/${dialog.kind}`, 'POST', { version: dialog.version })}>
      <p>{dialog.kind === 'submit'
        ? 'The saved marks and grade bands will be locked during verification and approval.'
        : 'Scoped result readers will see this marks register. Published results are immutable.'}</p>
    </FormDialog>}
  </>;
}

export function AssessmentRecord() {
  const { assessmentId } = useParams();
  const assessment = useGroupQuery<AssessmentDetail>(`/assessments/${assessmentId}`);
  return <QueryView query={assessment}>{(data) => <AssessmentWorkspace key={data.id} assessment={data} />}</QueryView>;
}

import { useState } from 'react';
import { Button } from '@mui/material';
import ArrowBack from '@mui/icons-material/ArrowBack';
import { Link, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import { Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SelectField, StatusPill, formText, formatDate } from '../../components/ui';
import type { Named, Page } from '../../services/types';

type Policy = { version: number; curriculum_id: string; credential: string; minimum_credits: string };
type Evidence = { course_id: string; code: string; name: string; earned_credits: string; equivalent_course_code: string | null };
type ElectiveCompletion = Named & { minimum_passes: number; published_passes: number };
type Eligibility = { eligible: boolean; standing: string; earned_credits: string; missing_required_codes: string[]; reasons: string[]; elective_baskets: ElectiveCompletion[] };
type Award = {
  id: string; credential: string; award_date: string; earned_credits: string; minimum_credits: string;
  policy_version: number; courses: Evidence[]; status: string; version: number; submitted_at: string; awarded_at: string | null;
  elective_baskets: ElectiveCompletion[];
};
type GraduationRecord = Page<Award> & {
  name: string; registration_number: string; regulation: Named | null; policy: Policy | null;
  eligibility: Eligibility | null; active_request: boolean;
};
type Dialog = { kind: 'policy'; policy: Policy | null } | { kind: 'submit'; version: number } | { kind: 'award'; award: Award };

function ElectiveEvidence({ baskets }: { baskets: ElectiveCompletion[] }) {
  return baskets.length > 0 && <ul className="history-list">
    {baskets.map((basket) => <li key={basket.id}>{basket.name} · {basket.published_passes} of {basket.minimum_passes} published passes required</li>)}
  </ul>;
}

export function Graduation() {
  const { studentId } = useParams();
  const base = `/students/${studentId}`;
  const path = `${base}/graduation`;
  const canList = useCan('student.read');
  const canReadHistory = useCan('student.history.read');
  const canConfigure = useCan('graduation.configure');
  const canSubmitGraduation = useCan('graduation.submit');
  const canSubmitApproval = useCan('approval.submit');
  const canReadApprovals = useCan('approval.read');
  const canAward = useCan('graduation.award');
  const canReadAlumni = useCan('alumni.read');
  const write = useGroupWrite();
  const [offset, setOffset] = useState(0);
  const [dialog, setDialog] = useState<Dialog>();
  const record = useGroupQuery<GraduationRecord>(`${path}?offset=${offset}`);
  const curricula = useGroupQuery<Named[]>(`${path}/curricula`, dialog?.kind === 'policy');
  const close = () => setDialog(undefined);

  return <QueryView query={record}>{(student) => <>
    {canList && <Button component={Link} to="/students" startIcon={<ArrowBack />} className="back-link">Student records</Button>}
    <PageHeading title={`${student.name} · Graduation`} description={student.registration_number}>
      {canReadHistory && <Button component={Link} to={`${base}/academic-history`}>Academic history</Button>}
      {student.eligibility?.standing === 'graduated' && <StatusPill status="graduated" />}
      {canReadAlumni && student.items.some((award) => award.status === 'awarded') &&
        <Button component={Link} to={`/alumni/${studentId}`}>Alumni record</Button>}
    </PageHeading>
    <section className="panel detail-panel" aria-labelledby="graduation-eligibility">
      <h2 id="graduation-eligibility">Graduation eligibility</h2>
      {student.regulation && <p>{student.regulation.name}</p>}
      {student.eligibility && student.policy ? <>
        <dl className="record-details">
          <dt>Qualification</dt><dd>{student.policy.credential}</dd>
          <dt>Minimum credits</dt><dd>{student.policy.minimum_credits}</dd>
          <dt>Earned credits</dt><dd>{student.eligibility.earned_credits}</dd>
          <dt>Required courses outstanding</dt><dd>{student.eligibility.missing_required_codes.join(', ') || 'None'}</dd>
        </dl>
        <ElectiveEvidence baskets={student.eligibility.elective_baskets} />
        {student.eligibility.standing !== 'graduated' && <>
          <p><StatusPill status={student.eligibility.eligible ? 'eligible' : 'held'} /></p>
          {student.eligibility.reasons.length > 0 && <ul className="history-list">{student.eligibility.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>}
          {student.active_request && <p>A graduation request awaits review or award.</p>}
          {canSubmitGraduation && canSubmitApproval && <Button variant="contained" disabled={!student.eligibility.eligible || student.active_request}
            onClick={() => setDialog({ kind: 'submit', version: student.policy!.version })}>Request graduation</Button>}
        </>}
      </> : <p>{student.regulation ? 'No graduation policy is configured for this regulation.' : 'A section placement is required for graduation.'}</p>}
      {canConfigure && student.regulation && <Button variant="outlined" onClick={() => setDialog({ kind: 'policy', policy: student.policy })}>Configure graduation policy</Button>}
    </section>
    <section className="panel" aria-labelledby="graduation-requests">
      <div className="panel-heading"><h2 id="graduation-requests">Graduation requests and awards</h2></div>
      {student.items.length ? <div className="table-wrap"><table>
        <thead><tr><th>Qualification</th><th>Award date</th><th>Credits</th><th>Status</th><th>Reviewed evidence</th>
          {(canReadApprovals || canAward) && <th>Actions</th>}</tr></thead>
        <tbody>{student.items.map((award) => <tr key={award.id}>
          <td><strong>{award.credential}</strong><small className="table-subtitle">Requested {formatDate(award.submitted_at)}</small></td>
          <td>{formatDate(award.award_date)}</td><td>{award.earned_credits}</td><td><StatusPill status={award.status} /></td>
          <td><details>
            <summary>Course evidence</summary>
            <p>Policy version {award.policy_version} · {award.minimum_credits} credits required</p>
            <ul>{award.courses.map((course) => <li key={course.course_id}>
              {course.code} · {course.name} · {course.earned_credits} credits
              {course.equivalent_course_code && <small className="table-subtitle">Recognized from {course.equivalent_course_code}</small>}
            </li>)}</ul>
            <ElectiveEvidence baskets={award.elective_baskets} />
          </details></td>
          {(canReadApprovals || canAward) && <td>
            {canReadApprovals && <Button component={Link} to={`/approvals/${award.id}`} size="small">Open graduation review</Button>}
            {canAward && award.status === 'approved' && <Button size="small" onClick={() => setDialog({ kind: 'award', award })}>Award graduation</Button>}
          </td>}
        </tr>)}</tbody>
      </table></div> : <Empty title="No graduation requests recorded" />}
      <Pagination offset={offset} hasMore={student.has_more} onChange={setOffset} />
    </section>
    {dialog?.kind === 'policy' && <FormDialog title="Configure graduation policy" submitLabel="Save graduation policy" close={close}
      submit={(form) => write(`${path}/policy`, 'PUT', {
        version: dialog.policy?.version ?? 0, curriculum_id: formText(form, 'curriculum_id'),
        credential: formText(form, 'credential'), minimum_credits: formText(form, 'minimum_credits'),
      })}>
      <QueryView query={curricula}>{(choices) => <SelectField name="curriculum_id" label="Curriculum version" options={choices} required
        defaultValue={dialog.policy?.curriculum_id ?? ''} />}</QueryView>
      <Field name="credential" label="Qualification name" required defaultValue={dialog.policy?.credential ?? ''}
        slotProps={{ htmlInput: { maxLength: 160 } }} />
      <Field name="minimum_credits" label="Minimum graduation credits" type="number" required defaultValue={dialog.policy?.minimum_credits ?? ''}
        slotProps={{ htmlInput: { min: 0.01, step: 0.01 } }} />
    </FormDialog>}
    {dialog?.kind === 'submit' && <FormDialog title="Request graduation" submitLabel="Send graduation for review"
      close={() => { close(); setOffset(0); }} submit={(form) => write(`${path}/requests`, 'POST', {
        policy_version: dialog.version, award_date: formText(form, 'award_date'),
      })}>
      <Field name="award_date" label="Award date" type="date" required defaultValue={new Date().toISOString().slice(0, 10)}
        slotProps={{ inputLabel: { shrink: true } }} />
    </FormDialog>}
    {dialog?.kind === 'award' && <FormDialog title="Award approved graduation" submitLabel="Confirm graduation award" close={close}
      submit={() => write(`${path}/requests/${dialog.award.id}/award`, 'POST', { version: dialog.award.version })}>
      <p>Award {dialog.award.credential} on {formatDate(dialog.award.award_date)} and record {student.name} as graduated.</p>
    </FormDialog>}
  </>}</QueryView>;
}

import { useState } from 'react';
import { Button } from '@mui/material';
import ArrowBack from '@mui/icons-material/ArrowBack';
import { Link, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite, useWorkspace } from '../../app/workspace';
import { Empty, Field, FormDialog, PageHeading, Pagination, QueryView, StatusPill, formText, formatDate } from '../../components/ui';
import type { Page } from '../../services/types';
import { Cohort } from './Cohort';
import type { PlacementHistory, Report } from './model';

type Action = { kind: 'apply' | 'reversals'; version: number } | { kind: 'reverse'; version: number; reversalId: string };

export function RolloverRecord() {
  const { rolloverId } = useParams();
  const { access } = useWorkspace();
  const [offset, setOffset] = useState(0);
  const [action, setAction] = useState<Action>();
  const canApply = useCan('progression.execute');
  const canSubmit = useCan('approval.submit');
  const canReadApproval = useCan('approval.read');
  const approvalScope = access?.scope_kind === 'group' || access?.scope_kind === 'institution';
  const write = useGroupWrite();
  const base = `/progression/rollovers/${rolloverId}`;
  const report = useGroupQuery<Report>(`${base}?offset=${offset}`);

  return <QueryView query={report}>{({ rollover, items, has_more }) => {
    const reversal = rollover.reversal;
    const requestable = !reversal || ['rejected', 'returned', 'cancelled'].includes(reversal.status);
    return <>
      <Button component={Link} to="/progression" startIcon={<ArrowBack />}>Academic progression</Button>
      <PageHeading title={rollover.transition === 'year' ? 'Year rollover' : 'Semester rollover'}
        description={`${rollover.source_name} → ${rollover.target_name}`}>
        <StatusPill status={rollover.status} />
        {approvalScope && canReadApproval && <Button component={Link} to={`/approvals/${rollover.id}`}>Open rollover review</Button>}
        {canApply && rollover.status === 'approved' && <Button variant="contained"
          onClick={() => setAction({ kind: 'apply', version: rollover.version })}>Apply rollover</Button>}
        {canApply && canSubmit && approvalScope && rollover.status === 'applied' && requestable &&
          <Button variant="outlined" onClick={() => setAction({ kind: 'reversals', version: rollover.version })}>Request reversal</Button>}
      </PageHeading>
      <section className="panel">
        <div className="panel-heading">
          <div><h2>Rollover roster</h2><p>Policy version {rollover.policy.version} · Submitted {formatDate(rollover.submitted_at)}</p></div>
        </div>
        {reversal && <div className="panel-heading">
          <div><StatusPill status={reversal.applied_at ? 'reversed' : reversal.status} /><p>{reversal.reason}</p></div>
          <div className="row-actions">
            {approvalScope && canReadApproval && <Button component={Link} to={`/approvals/${reversal.id}`}>Open reversal review</Button>}
            {canApply && reversal.status === 'approved' && !reversal.applied_at && <Button variant="contained"
              onClick={() => setAction({ kind: 'reverse', version: reversal.version, reversalId: reversal.id })}>Apply reversal</Button>}
          </div>
        </div>}
        <Cohort rows={items} summary={rollover.summary} showPlacement />
        <Pagination offset={offset} hasMore={has_more} onChange={setOffset} />
      </section>
      {action && <FormDialog title={{ apply: 'Apply approved rollover', reversals: 'Request a reversal', reverse: 'Apply approved reversal' }[action.kind]}
        submitLabel={action.kind === 'reversals' ? 'Send reversal for review' : 'Confirm movement'}
        close={() => setAction(undefined)}
        submit={(values) => write(`${base}/${action.kind}`, 'POST', {
          version: action.version,
          ...(action.kind === 'reverse' ? { reversal_id: action.reversalId } : {}),
          ...(action.kind === 'reversals' ? { reason: formText(values, 'reason') } : {}),
        })}>
        {action.kind === 'reversals' ? <Field label="Reversal reason" name="reason" required multiline minRows={3}
          slotProps={{ htmlInput: { maxLength: 600 } }} /> : <p>
          {action.kind === 'apply' ? 'Move the eligible and exception students in the reviewed roster to the destination section.'
            : 'Restore the affected students to their previous section. Both movements remain in the placement history.'}
        </p>}
      </FormDialog>}
    </>;
  }}</QueryView>;
}

export function StudentPlacementHistory() {
  const { studentId } = useParams();
  const canReadSectionChanges = useCan('student.placement.read');
  const canReadStudents = useCan('student.read');
  const [offset, setOffset] = useState(0);
  const history = useGroupQuery<Page<PlacementHistory>>(`/progression/students/${studentId}/history?offset=${offset}`);
  return <>
    {canReadStudents && <Button component={Link} to="/students" startIcon={<ArrowBack />}>Student records</Button>}
    <PageHeading title="Placement history" />
    <section className="panel">
      <QueryView query={history}>{({ items, has_more }) => <>
        {items.length ? <div className="table-wrap"><table>
          <thead><tr><th>Source</th><th>Destination</th><th>Moved</th><th>Reversed</th></tr></thead>
          <tbody>{items.map((item) => <tr key={item.rollover_id ?? item.section_change_id}>
            <td>{item.source_name}</td>
            <td>{item.rollover_id ? <Link className="table-link" to={`/progression/rollovers/${item.rollover_id}`}>{item.target_name}</Link>
              : canReadSectionChanges ? <Link className="table-link" to={`/students/${studentId}/placement`}>{item.target_name}</Link> : item.target_name}</td>
            <td>{formatDate(item.moved_at)}</td><td>{item.reversed_at ? formatDate(item.reversed_at) : '—'}</td>
          </tr>)}</tbody>
        </table></div> : <Empty title="No placement movements to show" />}
        <Pagination offset={offset} hasMore={has_more} onChange={setOffset} />
      </>}</QueryView>
    </section>
  </>;
}

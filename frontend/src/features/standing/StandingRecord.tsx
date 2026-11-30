import { useState } from 'react';
import { Button } from '@mui/material';
import ArrowBack from '@mui/icons-material/ArrowBack';
import { Link, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import {
  Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SelectField, StatusPill, formText, formatDate,
} from '../../components/ui';
import type { Page } from '../../services/types';

const actionNames = {
  detain: 'Detain',
  suspend: 'Suspend',
  reinstate: 'Reinstate',
  record_absconded: 'Record as absconded',
  discontinue: 'Discontinue',
  expire: 'Expire registration',
  readmit: 'Readmit',
};
type StandingAction = keyof typeof actionNames;
type StandingChange = {
  id: string; action: StandingAction; previous_status: string; target_status: string; reason: string;
  status: string; version: number; submitted_at: string; applied_at: string | null;
};
type Standing = Page<StandingChange> & {
  name: string; registration_number: string; current_status: string; current_version: number;
  available_actions: StandingAction[];
};
type Dialog = { kind: 'request'; version: number; actions: StandingAction[] } | { kind: 'apply'; change: StandingChange };

export function StandingRecord() {
  const { studentId } = useParams();
  const canSeeStudents = useCan('student.read');
  const canReview = useCan('approval.read');
  const canManage = useCan('student.standing.manage');
  const canReadGraduation = useCan('graduation.read');
  const canReadPlacement = useCan('student.placement.read');
  const write = useGroupWrite();
  const [offset, setOffset] = useState(0);
  const [dialog, setDialog] = useState<Dialog>();
  const base = `/students/${studentId}/standing`;
  const record = useGroupQuery<Standing>(`${base}?offset=${offset}`);
  return <QueryView query={record}>{(student) => <>
    {canSeeStudents && <Button component={Link} to="/students" startIcon={<ArrowBack />}>Student records</Button>}
    <PageHeading title={`${student.name} · Academic standing`} description={student.registration_number}>
      <StatusPill status={student.current_status} />
      {canReadPlacement && <Button component={Link} to={`/students/${studentId}/placement`}>Manage placement</Button>}
      {student.current_status === 'graduated' && canReadGraduation && <Button component={Link} to={`/students/${studentId}/graduation`}>View graduation</Button>}
      {student.available_actions.length > 0 && <Button variant="contained" onClick={() =>
        setDialog({ kind: 'request', version: student.current_version, actions: student.available_actions })
      }>Request standing change</Button>}
    </PageHeading>
    <section className="panel">
      <div className="panel-heading"><h2>Standing history</h2></div>
      {student.items.length ? <div className="table-wrap"><table>
        <thead><tr><th>Action</th><th>Transition</th><th>Reason</th><th>Status</th><th>Applied</th>
          {(canReview || canManage) && <th>Actions</th>}</tr></thead>
        <tbody>{student.items.map((item) => <tr key={item.id}>
          <td>{actionNames[item.action]}<small className="table-subtitle">{formatDate(item.submitted_at)}</small></td>
          <td><StatusPill status={item.previous_status} /> → <StatusPill status={item.target_status} /></td>
          <td>{item.reason}</td><td><StatusPill status={item.status} /></td>
          <td>{item.applied_at ? formatDate(item.applied_at) : '—'}</td>
          {(canReview || canManage) && <td>
            {canReview && <Button component={Link} to={`/approvals/${item.id}`} size="small">Open standing review</Button>}
            {canManage && item.status === 'approved' && <Button size="small" onClick={() => setDialog({ kind: 'apply', change: item })}>Apply change</Button>}
          </td>}
        </tr>)}</tbody>
      </table></div> : <Empty title="No standing changes recorded" />}
      <Pagination offset={offset} hasMore={student.has_more} onChange={setOffset} />
    </section>
    {dialog?.kind === 'request' && <FormDialog title="Request standing change" submitLabel="Send for review"
      close={() => { setDialog(undefined); setOffset(0); }}
      submit={(form) => write(`${base}/requests`, 'POST', {
        current_version: dialog.version, action: formText(form, 'action'), reason: formText(form, 'reason'),
      })}>
      <SelectField name="action" label="Standing action" required options={dialog.actions.map((id) => ({ id, name: actionNames[id] }))} />
      <Field label="Reason for change" name="reason" required multiline minRows={3}
        slotProps={{ htmlInput: { maxLength: 600 } }} />
    </FormDialog>}
    {dialog?.kind === 'apply' && <FormDialog title="Apply approved standing change" submitLabel="Confirm standing change"
      close={() => setDialog(undefined)}
      submit={() => write(`${base}/requests/${dialog.change.id}/apply`, 'POST', { version: dialog.change.version })}>
      <p>{actionNames[dialog.change.action]} this student using the reviewed decision. Their existing records remain available.</p>
    </FormDialog>}
  </>}</QueryView>;
}

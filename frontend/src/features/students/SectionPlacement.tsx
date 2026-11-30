import { useState } from 'react';
import { Alert, Button } from '@mui/material';
import ArrowBack from '@mui/icons-material/ArrowBack';
import { Link, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import { Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SearchField, SelectField, StatusPill, formText, formatDate } from '../../components/ui';
import { params } from '../../services/api';
import type { Named, Page } from '../../services/types';

type Choice = Named & { available_seats: number | null };
type Change = {
  id: string; source: Named | null; target: Named; readmission_id: string | null; reason: string; status: string; version: number;
  submitted_at: string; applied_at: string | null; closed_at: string | null; closure_reason: string | null;
};
type Placement = Page<Change> & {
  name: string; registration_number: string; current_section: Named | null; current_movement_id: string | null;
  available_readmission_id: string | null; held_reason: string | null; can_request: boolean;
};
type Dialog = { kind: 'request'; source: string | null; movement: string | null; readmission: string | null }
  | { kind: 'apply' | 'close'; change: Change };

function DestinationField({ path, readmission }: { path: string; readmission: string | null }) {
  const [q, setQ] = useState('');
  const [target, setTarget] = useState('');
  const choices = useGroupQuery<Choice[]>(`${path}/destinations${params({ q, readmission_id: readmission })}`);
  return <>
    <SearchField label="Find a section" value={q} onChange={(value) => { setQ(value); setTarget(''); }} />
    <QueryView query={choices}>{(items) => <>
      <SelectField label="Destination section" name="target" required value={target} onChange={(event) => setTarget(event.target.value)}
        options={items.map(({ id, name, available_seats }) => ({ id,
          name: available_seats === null ? name : `${name} · ${available_seats} available`,
        }))} />
      {!items.length && <p>No matching sections with available seats.</p>}
    </>}</QueryView>
  </>;
}

export function SectionPlacement() {
  const { studentId } = useParams();
  const path = `/students/${studentId}/placement`;
  const canList = useCan('student.read');
  const canReview = useCan('approval.read');
  const canManage = useCan('student.placement.manage');
  const [offset, setOffset] = useState(0);
  const [dialog, setDialog] = useState<Dialog>();
  const write = useGroupWrite();
  const record = useGroupQuery<Placement>(`${path}?offset=${offset}`);
  const close = () => setDialog(undefined);

  return <QueryView query={record}>{(student) => <>
    {canList && <Button component={Link} to="/students" startIcon={<ArrowBack />} className="back-link">Student records</Button>}
    <PageHeading title={`${student.name} · Section placement`} description={student.registration_number}>
      {student.can_request && <>
        <Button variant="contained" onClick={() => setDialog({ kind: 'request', source: student.current_section?.id ?? null,
          movement: student.current_movement_id, readmission: null })}>Request section change</Button>
        {student.available_readmission_id && <Button variant="outlined" onClick={() => setDialog({ kind: 'request',
          source: student.current_section?.id ?? null, movement: student.current_movement_id,
          readmission: student.available_readmission_id,
        })}>Request readmission placement</Button>}
      </>}
    </PageHeading>
    <section className="panel detail-panel">
      <h2>Current section</h2>
      <p>{student.current_section?.name ?? 'Unassigned'}</p>
      {student.held_reason && <Alert severity="warning">{student.held_reason}</Alert>}
    </section>
    <section className="panel" aria-labelledby="section-changes-heading">
      <div className="panel-heading"><h2 id="section-changes-heading">Section change history</h2></div>
      {student.items.length ? <div className="table-wrap"><table>
        <thead><tr><th>From</th><th>To</th><th>Reason</th><th>Status</th><th>Applied</th>{(canReview || canManage) && <th>Actions</th>}</tr></thead>
        <tbody>{student.items.map((change) => <tr key={change.id}>
          <td>{change.source?.name ?? 'Unassigned'}</td><td>{change.target.name}</td>
          <td>{change.reason}<small className="table-subtitle">{change.readmission_id ? 'Readmission placement · ' : ''}Requested {formatDate(change.submitted_at)}</small></td>
          <td><StatusPill status={change.status} />{change.closed_at && <small className="table-subtitle">{formatDate(change.closed_at)} · {change.closure_reason}</small>}</td>
          <td>{change.applied_at ? formatDate(change.applied_at) : '—'}</td>
          {(canReview || canManage) && <td>
            {canReview && <Button size="small" component={Link} to={`/approvals/${change.id}`}>Open section review</Button>}
            {canManage && change.status === 'approved' && <>
              <Button size="small" onClick={() => setDialog({ kind: 'apply', change })}>Apply section change</Button>
              <Button size="small" onClick={() => setDialog({ kind: 'close', change })}>Close request</Button>
            </>}
          </td>}
        </tr>)}</tbody>
      </table></div> : <Empty title="No section changes recorded" />}
      <Pagination offset={offset} hasMore={student.has_more} onChange={setOffset} />
    </section>
    {dialog?.kind === 'request' && <FormDialog title={dialog.readmission ? 'Request readmission placement' : 'Request section change'} submitLabel="Send for review"
      close={() => { close(); setOffset(0); }} submit={(form) => write(`${path}/requests`, 'POST', {
        source_section_id: dialog.source, source_movement_id: dialog.movement,
        readmission_id: dialog.readmission,
        target_section_id: formText(form, 'target'), reason: formText(form, 'reason'),
      })}>
      <DestinationField path={path} readmission={dialog.readmission} />
      <Field label="Reason for section change" name="reason" multiline minRows={3} required slotProps={{ htmlInput: { maxLength: 600 } }} />
    </FormDialog>}
    {dialog?.kind === 'apply' && <FormDialog title="Apply approved section change" submitLabel="Confirm section change" close={close}
      submit={() => write(`${path}/requests/${dialog.change.id}/apply`, 'POST', { version: dialog.change.version })}>
      <p>Place this student in {dialog.change.target.name}.</p>
    </FormDialog>}
    {dialog?.kind === 'close' && <FormDialog title="Close an approved request" submitLabel="Confirm closure" close={close}
      submit={(form) => write(`${path}/requests/${dialog.change.id}/close`, 'POST', { version: dialog.change.version, reason: formText(form, 'reason') })}>
      <Field label="Reason for closing" name="reason" multiline minRows={3} required slotProps={{ htmlInput: { maxLength: 600 } }} />
    </FormDialog>}
  </>}</QueryView>;
}

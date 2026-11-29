import { useState } from 'react';
import { Button } from '@mui/material';
import { Link } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite, useWorkspace } from '../../app/workspace';
import { Empty, Field, FormDialog, Pagination, QueryView, SelectField, StatusPill, formText } from '../../components/ui';
import type { AttendanceCorrection, Page } from '../../services/types';
import { attendanceOptions, markLabel } from './model';
import type { AttendanceStudent } from './model';

export function useCanRequestCorrection() {
  const { access } = useWorkspace();
  const recordsAttendance = useCan('attendance.record');
  const submitsApprovals = useCan('approval.submit');
  return recordsAttendance && submitsApprovals && (access?.scope_kind === 'group' || access?.scope_kind === 'institution');
}

export function CorrectionDialog({ sessionId, student, close }: {
  sessionId: string; student: AttendanceStudent; close: () => void;
}) {
  const write = useGroupWrite();
  return <FormDialog title="Request attendance correction" submitLabel="Submit for approval" close={close}
    submit={(values) => write(`/timetable/sessions/${sessionId}/attendance-corrections`, 'POST', {
      student_id: student.id, expected_mark: student.mark,
      requested_mark: formText(values, 'requested_mark'), reason: formText(values, 'reason'),
    })}>
    <p>{student.name} · {student.registration_number} · Current mark {student.mark && markLabel(student.mark)}</p>
    <SelectField name="requested_mark" label="Corrected mark" required
      options={attendanceOptions.filter(({ id }) => id !== student.mark)} />
    <Field name="reason" label="Reason for correction" required multiline minRows={3}
      slotProps={{ htmlInput: { maxLength: 600 } }} />
  </FormDialog>;
}

export function CorrectionHistory({ sessionId }: { sessionId: string }) {
  const { access } = useWorkspace();
  const readsApprovals = useCan('approval.read');
  const canOpenApproval = readsApprovals && (access?.scope_kind === 'group' || access?.scope_kind === 'institution');
  const [offset, setOffset] = useState(0);
  const history = useGroupQuery<Page<AttendanceCorrection>>(
    `/timetable/sessions/${sessionId}/attendance-corrections?offset=${offset}`,
  );
  return <section className="detail-panel">
    <div className="panel-heading"><h2>Attendance corrections</h2></div>
    <QueryView query={history}>{(data) => <>
      {data.items.length ? <div className="table-wrap"><table>
        <thead><tr><th>Student</th><th>Previous mark</th><th>Requested mark</th><th>Reason</th><th>Status</th>
          {canOpenApproval && <th>Approval</th>}</tr></thead>
        <tbody>{data.items.map((item) => <tr key={item.approval_id}>
          <td>{item.student_name}<small className="table-subtitle">{item.registration_number}</small></td>
          <td>{markLabel(item.previous_mark)}</td><td>{markLabel(item.requested_mark)}</td>
          <td>{item.reason}</td><td><StatusPill status={item.status} /></td>
          {canOpenApproval && <td><Button component={Link} size="small" to={`/approvals/${item.approval_id}`}>Open request</Button></td>}
        </tr>)}</tbody>
      </table></div> : <Empty title="No correction requests for this session" />}
      <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
    </>}</QueryView>
  </section>;
}

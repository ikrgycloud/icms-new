import { useState } from 'react';
import { Alert, Button } from '@mui/material';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import { Empty, FormDialog, Pagination, QueryView, SelectField, StatusPill, formatDate } from '../../components/ui';
import { explain } from '../../services/api';
import type { AttendanceMark, Page } from '../../services/types';
import { CorrectionDialog, CorrectionHistory, useCanRequestCorrection } from './Corrections';
import { attendanceOptions } from './model';
import type {
  AttendanceSheet, AttendanceStudent, AttendanceSummaryRow, TeachingSession,
} from './model';

function AttendanceEditor({ meeting, sheet, active, reload }: {
  meeting: TeachingSession; sheet: AttendanceSheet; active: boolean; reload: () => void;
}) {
  const canRecord = useCan('attendance.record');
  const canCorrect = useCanRequestCorrection() && sheet.status === 'finalized';
  const write = useGroupWrite();
  const [marks, setMarks] = useState<Record<string, AttendanceMark | ''>>(() =>
    Object.fromEntries(sheet.students.map(({ id, mark }) => [id, mark ?? ''])));
  const [pending, setPending] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [correcting, setCorrecting] = useState<AttendanceStudent>();
  const [error, setError] = useState('');
  const students = sheet.students;
  const editable = active && canRecord && (sheet.status === 'scheduled' || sheet.status === 'draft');
  const complete = students.length > 0 && students.every(({ id }) => !!marks[id]);

  function save(finalize: boolean) {
    return write(`/timetable/sessions/${meeting.id}/attendance`, 'PUT', {
      version: sheet.version,
      marks: students.map(({ id }) => ({ student_id: id, mark: marks[id] })),
      finalize,
    });
  }

  async function saveDraft() {
    setPending(true);
    setError('');
    try {
      await save(false);
    } catch (reason) {
      setError(explain(reason));
    } finally {
      setPending(false);
    }
  }

  if (!students.length) return <Empty title={sheet.status === 'cancelled' ? 'This session was cancelled' : 'No registered students'} />;
  return <>
    <div className="panel-heading">
      <StatusPill status={sheet.status} />
      {editable && <Button size="small" disabled={pending} onClick={() => setMarks(
        Object.fromEntries(students.map(({ id }) => [id, 'present'])),
      )}>Mark all present</Button>}
    </div>
    {error && <Alert severity="error" action={<Button color="inherit" onClick={reload}>Reload sheet</Button>}>{error}</Alert>}
    <div className="table-wrap"><table>
      <thead><tr><th>Registration number</th><th>Student</th><th>Attendance mark</th>{canCorrect && <th>Actions</th>}</tr></thead>
      <tbody>{students.map((student) => <tr key={student.id}>
        <td>{student.registration_number}</td><td>{student.name}</td>
        <td>{editable ? <SelectField label={`Mark for ${student.name} · ${student.registration_number}`}
          options={attendanceOptions} value={marks[student.id] ?? ''} disabled={pending}
          onChange={(event) => setMarks({ ...marks, [student.id]: event.target.value as AttendanceMark | '' })} />
          : student.mark ? <StatusPill status={student.mark} /> : 'Unmarked'}</td>
        {canCorrect && <td><Button size="small" onClick={() => setCorrecting(student)}>Request correction</Button></td>}
      </tr>)}</tbody>
    </table></div>
    {editable && <div className="pagination">
      <span>Mark every student before saving.</span>
      <Button disabled={!complete || pending} loading={pending} onClick={() => void saveDraft()}>Save draft</Button>
      <Button variant="contained" disabled={!complete || pending} onClick={() => setConfirming(true)}>Finalize attendance</Button>
    </div>}
    {confirming && <FormDialog title="Finalize attendance" submitLabel="Finalize" close={() => setConfirming(false)}
      submit={() => save(true)}><p>Finalize attendance for {students.length} students? Finalized marks are locked.</p></FormDialog>}
    {correcting && <CorrectionDialog sessionId={meeting.id} student={correcting} close={() => setCorrecting(undefined)} />}
  </>;
}

function AttendanceSummary({ offeringId }: { offeringId: string }) {
  const [offset, setOffset] = useState(0);
  const summary = useGroupQuery<Page<AttendanceSummaryRow>>(`/timetable/offerings/${offeringId}/attendance-summary?offset=${offset}`);
  return <section className="detail-panel">
    <div className="panel-heading"><div><h2>Course attendance totals</h2><p>Totals include finalized sessions.</p></div></div>
    <QueryView query={summary}>{(data) => <>
      {data.items.length ? <div className="table-wrap"><table>
        <thead><tr><th>Registration number</th><th>Student</th>
          {attendanceOptions.map(({ id, name }) => <th key={id}>{name}</th>)}</tr></thead>
        <tbody>{data.items.map((student) => <tr key={student.id}>
          <td>{student.registration_number}</td><td>{student.name}</td>
          {attendanceOptions.map(({ id }) => <td key={id}>{student[id]}</td>)}
        </tr>)}</tbody>
      </table></div> : <Empty title="No finalized attendance for this course" />}
      <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
    </>}</QueryView>
  </section>;
}

export function Attendance({ meeting, active }: { meeting: TeachingSession; active: boolean }) {
  const [showSummary, setShowSummary] = useState(false);
  const [showCorrections, setShowCorrections] = useState(false);
  const sheet = useGroupQuery<AttendanceSheet>(`/timetable/sessions/${meeting.id}/attendance`);
  return <>
    <section className="detail-panel">
      <div className="panel-heading">
        <div><h2>Attendance · {meeting.course_code}</h2><p>{formatDate(meeting.session_date)} · {meeting.starts_at.slice(0, 5)}</p></div>
        <div className="row-actions">
          {sheet.data?.status === 'finalized' && <Button aria-expanded={showCorrections} onClick={() => setShowCorrections(!showCorrections)}>
            {showCorrections ? 'Hide corrections' : 'Show corrections'}
          </Button>}
          <Button aria-expanded={showSummary} onClick={() => setShowSummary(!showSummary)}>
            {showSummary ? 'Hide course totals' : 'Show course totals'}
          </Button>
        </div>
      </div>
      <QueryView query={sheet}>{(data) => <AttendanceEditor key={data.version} meeting={meeting} sheet={data}
        active={active} reload={() => void sheet.refetch()} />}</QueryView>
    </section>
    {showCorrections && <CorrectionHistory sessionId={meeting.id} />}
    {showSummary && <AttendanceSummary offeringId={meeting.offering_id} />}
  </>;
}

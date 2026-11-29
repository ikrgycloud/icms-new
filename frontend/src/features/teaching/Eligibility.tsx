import { useState } from 'react';
import { Button, Checkbox, FormControlLabel } from '@mui/material';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import { Empty, Field, FormDialog, Pagination, QueryView, StatusPill, formText } from '../../components/ui';
import { params } from '../../services/api';
import type { Page } from '../../services/types';
import { attendanceOptions } from './model';
import type { AttendancePolicy, EligibilityRow, Offering } from './model';

function PolicyForm({ offeringId, policy, close }: {
  offeringId: string; policy: AttendancePolicy | null; close: () => void;
}) {
  const write = useGroupWrite();
  return <FormDialog title="Configure attendance policy" submitLabel="Save policy" close={close}
    submit={(values) => write(`/timetable/offerings/${offeringId}/attendance-policy`, 'PUT', {
      version: policy?.version ?? 0,
      minimum_percent: formText(values, 'minimum_percent'),
      late_as_present: values.has('late_as_present'),
      excused_in_total: values.has('excused_in_total'),
    })}>
    <Field name="minimum_percent" label="Minimum attendance percentage" type="number" required
      defaultValue={policy?.minimum_percent ?? ''} slotProps={{ htmlInput: { min: 0, max: 100, step: '0.01' } }} />
    <FormControlLabel label="Late marks count as present" control={
      <Checkbox name="late_as_present" defaultChecked={policy?.late_as_present ?? true} />
    } />
    <FormControlLabel label="Excused marks count toward the total" control={
      <Checkbox name="excused_in_total" defaultChecked={policy?.excused_in_total ?? false} />
    } />
  </FormDialog>;
}

export function Eligibility({ offering, active }: { offering: Offering; active: boolean }) {
  const canConfigure = useCan('attendance.policy') && active;
  const [editing, setEditing] = useState(false);
  const [shortagesOnly, setShortagesOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const base = `/timetable/offerings/${offering.id}`;
  const eligibility = useGroupQuery<Page<EligibilityRow> & { policy: AttendancePolicy | null }>(
    `${base}/attendance-eligibility${params({ offset, shortages_only: shortagesOnly })}`,
  );
  return <>
    <div className="panel-heading">
      <div><h2>Attendance eligibility · {offering.course.code}</h2><p>Calculated from finalized sessions.</p></div>
      {canConfigure && eligibility.isSuccess && <Button variant="outlined" onClick={() => setEditing(true)}>Configure attendance policy</Button>}
    </div>
    <QueryView query={eligibility}>{(data) => <>
      <div className="filters">
        <span>{data.policy ? `Minimum attendance ${data.policy.minimum_percent}%` : 'No attendance policy configured'}</span>
        {data.policy && <FormControlLabel label="Show shortages only" control={
          <Checkbox checked={shortagesOnly} onChange={(_, checked) => { setShortagesOnly(checked); setOffset(0); }} />
        } />}
      </div>
      {data.items.length ? <div className="table-wrap"><table>
        <thead><tr><th>Registration number</th><th>Student</th>
          {attendanceOptions.map(({ id, name }) => <th key={id}>{name}</th>)}
          <th>Attendance</th><th>Status</th>
        </tr></thead>
        <tbody>{data.items.map((student) => <tr key={student.id}>
          <td>{student.registration_number}</td><td>{student.name}</td>
          {attendanceOptions.map(({ id }) => <td key={id}>{student[id]}</td>)}
          <td>{student.rate_percent === null ? '—' : `${student.rate_percent}%`}</td>
          <td><StatusPill status={student.status} /></td>
        </tr>)}</tbody>
      </table></div> : <Empty title={shortagesOnly ? 'No attendance shortages' : 'No students on this course roster'} />}
      <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
    </>}</QueryView>
    {editing && eligibility.isSuccess && <PolicyForm offeringId={offering.id} policy={eligibility.data.policy}
      close={() => { setEditing(false); setOffset(0); }} />}
  </>;
}

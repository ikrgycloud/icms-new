import { useRef, useState } from 'react';
import { Button } from '@mui/material';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import { Field, FormDialog, QueryView, SelectField, formText, formatDate } from '../../components/ui';
import { params } from '../../services/api';
import type { Named } from '../../services/types';

const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
  .map((name, index) => ({ id: String(index), name }));
type Window = { weekday: number; starts_at: string; ends_at: string };
type Absence = { starts_on: string; ends_on: string };
type Policy = {
  version: number; effective_on: string; published_at: string; weekly_minutes_limit: number | null;
  weekly_windows: Window[]; unavailable_dates: Absence[];
};
type WeeklyWorkload = {
  starts_on: string; ends_on: string; session_count: number; scheduled_minutes: number; finalized_minutes: number;
  weekly_minutes_limit: number | null;
};

function PlanningForm({ base, policy, close }: { base: string; policy: Policy | null; close: () => void }) {
  const write = useGroupWrite();
  const [windows, setWindows] = useState(() => (policy?.weekly_windows ?? []).map((row, id) => ({ ...row, id })));
  const [absences, setAbsences] = useState(() => (policy?.unavailable_dates ?? []).map((row, id) => ({ ...row, id })));
  const nextWindow = useRef(windows.length);
  const nextAbsence = useRef(absences.length);
  function setWindow(id: number, change: Partial<Window>) {
    setWindows((current) => current.map((row) => row.id === id ? { ...row, ...change } : row));
  }
  function setAbsence(id: number, change: Partial<Absence>) {
    setAbsences((current) => current.map((row) => row.id === id ? { ...row, ...change } : row));
  }
  return <FormDialog title="Publish faculty planning rules" submitLabel="Publish rules" close={close} submit={(form) => {
    const limit = formText(form, 'limit');
    return write(`${base}/planning`, 'POST', {
      expected_version: policy?.version ?? 0,
      weekly_minutes_limit: limit ? Number(limit) : null,
      weekly_windows: windows.map(({ weekday, starts_at, ends_at }) => ({ weekday, starts_at, ends_at })),
      unavailable_dates: absences.map(({ starts_on, ends_on }) => ({ starts_on, ends_on })),
    });
  }}>
    <Field label="Weekly teaching limit (minutes)" name="limit" defaultValue={policy?.weekly_minutes_limit ?? ''}
      type="number" helperText="Leave blank for an unlimited weekly load." slotProps={{ htmlInput: { min: 1, max: 10080, step: 1 } }} />
    <fieldset className="teaching-selection">
      <legend>Weekly availability</legend>
      {windows.map((row, index) => <fieldset className="teaching-selection" key={row.id}>
        <legend>Availability window {index + 1}</legend>
        <SelectField label="Weekday" options={weekdays} value={String(row.weekday)} required
          onChange={(event) => setWindow(row.id, { weekday: Number(event.target.value) })} />
        <Field label="Available from" type="time" value={row.starts_at.slice(0, 5)} required
          slotProps={{ inputLabel: { shrink: true } }} onChange={(event) => setWindow(row.id, { starts_at: event.target.value })} />
        <Field label="Available until" type="time" value={row.ends_at.slice(0, 5)} required
          slotProps={{ inputLabel: { shrink: true } }} onChange={(event) => setWindow(row.id, { ends_at: event.target.value })} />
        <Button size="small" onClick={() => setWindows((current) => current.filter((item) => item.id !== row.id))}>Remove window</Button>
      </fieldset>)}
      <Button size="small" disabled={windows.length >= 70}
        onClick={() => setWindows([...windows, { id: nextWindow.current++, weekday: 0, starts_at: '09:00', ends_at: '17:00' }])}>
        Add availability window
      </Button>
    </fieldset>
    <fieldset className="teaching-selection">
      <legend>Unavailable dates</legend>
      {absences.map((row, index) => <fieldset className="teaching-selection" key={row.id}>
        <legend>Unavailable range {index + 1}</legend>
        <Field label="First unavailable date" type="date" value={row.starts_on} required
          slotProps={{ inputLabel: { shrink: true } }} onChange={(event) => setAbsence(row.id, { starts_on: event.target.value })} />
        <Field label="Last unavailable date" type="date" value={row.ends_on} required
          slotProps={{ inputLabel: { shrink: true }, htmlInput: { min: row.starts_on } }}
          onChange={(event) => setAbsence(row.id, { ends_on: event.target.value })} />
        <Button size="small" onClick={() => setAbsences((current) => current.filter((item) => item.id !== row.id))}>Remove range</Button>
      </fieldset>)}
      <Button size="small" disabled={absences.length >= 200}
        onClick={() => setAbsences([...absences, { id: nextAbsence.current++, starts_on: '', ends_on: '' }])}>Add unavailable dates</Button>
    </fieldset>
  </FormDialog>;
}

export function FacultyPlanning({ faculty, active }: { faculty: Named; active: boolean }) {
  const canPlan = useCan('academic.plan');
  const [week, setWeek] = useState('');
  const [editing, setEditing] = useState(false);
  const base = `/faculty/${faculty.id}`;
  const policy = useGroupQuery<Policy | null>(`${base}/planning`);
  const workload = useGroupQuery<WeeklyWorkload>(`${base}/workload${params({ week_of: week })}`);
  return <section aria-labelledby="faculty-planning">
    <div className="panel-heading"><h2 id="faculty-planning">{faculty.name} · Availability and workload</h2>
      {canPlan && active && policy.isSuccess && <Button variant="outlined" onClick={() => setEditing(true)}>Configure planning rules</Button>}
    </div>
    <QueryView query={policy}>{(data) => <>
      {data && <p>Policy version {data.version} · Effective {formatDate(data.effective_on)}</p>}
      <dl className="record-details">
        <dt>Weekly availability</dt><dd>{data?.weekly_windows.length ? data.weekly_windows.map((row) =>
          `${weekdays[row.weekday].name} ${row.starts_at.slice(0, 5)}–${row.ends_at.slice(0, 5)}`).join(', ') : 'All teaching hours'}</dd>
        <dt>Unavailable dates</dt><dd>{data?.unavailable_dates.length ? data.unavailable_dates.map((row) =>
          row.starts_on === row.ends_on ? formatDate(row.starts_on) : `${formatDate(row.starts_on)} – ${formatDate(row.ends_on)}`).join(', ') : 'None recorded'}</dd>
      </dl>
      {editing && <PlanningForm base={base} policy={data} close={() => setEditing(false)} />}
    </>}</QueryView>
    <Field label="Week containing date" type="date" value={week} slotProps={{ inputLabel: { shrink: true } }}
      onChange={(event) => setWeek(event.target.value)} />
    <QueryView query={workload}>{(data) => <>
      <h3>{formatDate(data.starts_on)} – {formatDate(data.ends_on)}</h3>
      <dl className="record-details">
        <dt>Teaching sessions</dt><dd>{data.session_count}</dd>
        <dt>Booked minutes</dt><dd>{data.scheduled_minutes}</dd>
        <dt>Finalized minutes</dt><dd>{data.finalized_minutes}</dd>
        <dt>Weekly limit</dt><dd>{data.weekly_minutes_limit ? `${data.weekly_minutes_limit} minutes` : 'Unlimited'}</dd>
      </dl>
    </>}</QueryView>
  </section>;
}

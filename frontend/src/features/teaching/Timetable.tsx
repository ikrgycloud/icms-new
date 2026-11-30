import { useState } from 'react';
import { Button } from '@mui/material';
import Add from '@mui/icons-material/Add';
import { Link } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import {
  Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SearchField, SelectField, StatusPill, formText, formatDate,
} from '../../components/ui';
import { params } from '../../services/api';
import type { Named, Page } from '../../services/types';
import { SectionAcademicCalendar } from '../AcademicCalendars';
import { AcademicPicker } from './AcademicPicker';
import { Attendance } from './Attendance';
import type { AcademicChoice, Offering, SessionKind, TeachingSession, TeachingSpace } from './model';

const sessionTypes = [{ id: 'lecture', name: 'Lecture' }, { id: 'laboratory', name: 'Laboratory' }];

function ScheduleForm({ section, meeting, close }: {
  section: AcademicChoice; meeting: TeachingSession | null; close: () => void;
}) {
  const [roomSearch, setRoomSearch] = useState('');
  const [room, setRoom] = useState<TeachingSpace | null>(meeting ? {
    id: meeting.room_id, name: meeting.room_name, room_kind: meeting.room_kind, room_capacity: meeting.room_capacity,
  } : null);
  const [kind, setKind] = useState<SessionKind>(meeting?.session_kind ?? 'lecture');
  const [offering, setOffering] = useState<Named | null>(null);
  const [offset, setOffset] = useState(0);
  const write = useGroupWrite();
  const rooms = useGroupQuery<TeachingSpace[]>(`/timetable/sections/${section.id}/rooms${params({ q: roomSearch, session_kind: kind })}`);
  const offerings = useGroupQuery<Page<Offering>>(`/teaching/sections/${section.id}/offerings?offset=${offset}`, !meeting);
  const title = meeting ? 'Reschedule session' : 'Schedule session';
  return <FormDialog title={title} submitLabel={title} close={close} submit={(values) => {
    const period = {
      room_id: room?.id ?? '',
      session_kind: kind,
      session_date: formText(values, 'session_date'),
      starts_at: formText(values, 'starts_at'),
      ends_at: formText(values, 'ends_at'),
    };
    return meeting
      ? write(`/timetable/sessions/${meeting.id}`, 'PATCH', { ...period, version: meeting.version })
      : write('/timetable/sessions', 'POST', { ...period, offering_id: offering?.id ?? '' });
  }}>
    {!meeting && <QueryView query={offerings}>{(data) => {
      const choices = data.items.map(({ id, course }) => ({ id, name: `${course.code} · ${course.name}` }));
      const options = offering && !choices.some(({ id }) => id === offering.id) ? [offering, ...choices] : choices;
      if (!options.length && !offset) return <Empty title="Create a course offering for this section first" />;
      return <>
        <SelectField label="Course offering" options={options} value={offering?.id ?? ''} required
          onChange={(event) => setOffering(options.find(({ id }) => id === event.target.value) ?? null)} />
        <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
      </>;
    }}</QueryView>}
    <SelectField label="Session type" value={kind} options={sessionTypes} required onChange={(event) => {
      setKind(event.target.value === 'laboratory' ? 'laboratory' : 'lecture'); setRoom(null); setRoomSearch('');
    }} />
    <SearchField label="Find a room on this campus" value={roomSearch} onChange={setRoomSearch} />
    <QueryView query={rooms}>{(rows) => {
      const options = room && !rows.some(({ id }) => id === room.id) ? [room, ...rows] : rows;
      return <SelectField label="Room" options={options.map((space) => ({
        id: space.id, name: space.room_capacity ? `${space.name} · ${space.room_capacity} seats` : space.name,
      }))} value={room?.id ?? ''} required
        onChange={(event) => setRoom(options.find(({ id }) => id === event.target.value) ?? null)}
        helperText={options.length ? undefined : kind === 'laboratory' ? 'Choose an active laboratory on this campus.' : 'Add an active room in the organization directory.'} />;
    }}</QueryView>
    <Field type="date" label="Session date" name="session_date" defaultValue={meeting?.session_date} required
      slotProps={{ inputLabel: { shrink: true } }} />
    <Field type="time" label="Start time (campus local)" name="starts_at" defaultValue={meeting?.starts_at.slice(0, 5)} required
      slotProps={{ inputLabel: { shrink: true } }} />
    <Field type="time" label="End time (campus local)" name="ends_at" defaultValue={meeting?.ends_at.slice(0, 5)} required
      slotProps={{ inputLabel: { shrink: true } }} />
  </FormDialog>;
}

function SectionTimetable({ section }: { section: AcademicChoice }) {
  const canSchedule = useCan('academic.schedule') && section.active;
  const canReadAttendance = useCan('attendance.read');
  const [offset, setOffset] = useState(0);
  const [sessionKind, setSessionKind] = useState('');
  const [editing, setEditing] = useState<TeachingSession | null | undefined>();
  const [cancelling, setCancelling] = useState<TeachingSession>();
  const [attendanceId, setAttendanceId] = useState('');
  const [showCalendar, setShowCalendar] = useState(false);
  const write = useGroupWrite();
  const sessions = useGroupQuery<Page<TeachingSession>>(`/timetable/sections/${section.id}/sessions${params({ offset, session_kind: sessionKind })}`);
  return <>
    <div className="panel-heading">
      <div><h2>Teaching sessions</h2><p>Dates and times use the campus local clock.</p></div>
      <Button aria-expanded={showCalendar} onClick={() => setShowCalendar(!showCalendar)}>
        {showCalendar ? 'Hide semester calendar' : 'View semester calendar'}
      </Button>
      {canSchedule && <Button variant="contained" startIcon={<Add />} onClick={() => setEditing(null)}>Schedule session</Button>}
    </div>
    {showCalendar && <SectionAcademicCalendar sectionId={section.id} />}
    <div className="filters"><SelectField label="Session type" placeholder="All session types" value={sessionKind}
      options={sessionTypes} onChange={(event) => { setSessionKind(event.target.value); setAttendanceId(''); setOffset(0); }} /></div>
    <QueryView query={sessions}>{(data) => {
      const selected = data.items.find(({ id }) => id === attendanceId);
      return <>
        {data.items.length ? <div className="table-wrap"><table>
          <thead><tr><th>Course</th><th>Type</th><th>Date</th><th>Time</th><th>Room</th><th>Faculty</th><th>Status</th>
            {(canSchedule || canReadAttendance) && <th>Actions</th>}</tr></thead>
          <tbody>{data.items.map((meeting) => <tr key={meeting.id}>
            <td><strong>{meeting.course_code}</strong><small className="table-subtitle">{meeting.course_name}</small></td>
            <td>{meeting.session_kind === 'laboratory' ? 'Laboratory' : 'Lecture'}</td>
            <td>{formatDate(meeting.session_date)}</td><td>{meeting.starts_at.slice(0, 5)}–{meeting.ends_at.slice(0, 5)}</td>
            <td>{meeting.room_name}</td><td>{meeting.faculty.map((item) => item.name).join(', ') || 'Unassigned'}</td>
            <td><StatusPill status={meeting.status} /></td>
            {(canSchedule || canReadAttendance) && <td>
              {canReadAttendance && meeting.status !== 'cancelled' && <Button size="small"
                aria-expanded={attendanceId === meeting.id}
                onClick={() => setAttendanceId(attendanceId === meeting.id ? '' : meeting.id)}>Attendance</Button>}
              {canSchedule && meeting.status === 'scheduled' && <>
                <Button size="small" onClick={() => setEditing(meeting)}>Reschedule</Button>
                <Button size="small" color="error" onClick={() => setCancelling(meeting)}>Cancel session</Button>
              </>}
            </td>}
          </tr>)}</tbody>
        </table></div> : <Empty title="No teaching sessions in this section" />}
        <Pagination offset={offset} hasMore={data.has_more} onChange={(value) => { setAttendanceId(''); setOffset(value); }} />
        {selected && canReadAttendance && <Attendance key={selected.id} meeting={selected} active={section.active} />}
      </>;
    }}</QueryView>
    {editing !== undefined && <ScheduleForm section={section} meeting={editing} close={() => setEditing(undefined)} />}
    {cancelling && <FormDialog title="Cancel teaching session" submitLabel="Cancel session"
      close={() => setCancelling(undefined)}
      submit={() => write(`/timetable/sessions/${cancelling.id}/cancel`, 'POST', { version: cancelling.version })}>
      <p>Cancel {cancelling.course_code} on {formatDate(cancelling.session_date)} at {cancelling.starts_at.slice(0, 5)}?</p>
    </FormDialog>}
  </>;
}

export function Timetable() {
  const [section, setSection] = useState<AcademicChoice | null>(null);
  return <>
    <PageHeading title="Timetable & attendance" description="Schedule section sessions and record student attendance.">
      <Button component={Link} to="/academics/calendars">Academic calendars</Button>
    </PageHeading>
    <section className="panel">
      <AcademicPicker kind="section" selected={section} select={setSection} />
      {section ? <SectionTimetable key={section.id} section={section} /> : <Empty title="Choose an academic section" />}
    </section>
  </>;
}

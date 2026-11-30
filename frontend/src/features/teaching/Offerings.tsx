import { useState } from 'react';
import { Button } from '@mui/material';
import Add from '@mui/icons-material/Add';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import { Empty, Field, FormDialog, Pagination, QueryView, SearchField, SelectField, StatusPill, formText } from '../../components/ui';
import { params } from '../../services/api';
import type { Page } from '../../services/types';
import { AssessmentList } from '../assessments/AssessmentList';
import { CourseResultList } from '../assessments/CourseResults';
import type { AcademicChoice, Curriculum, Offering, Registration, StudentChoice } from './model';
import { AcademicPicker } from './AcademicPicker';
import { Eligibility } from './Eligibility';
import { FacultyAllocations } from './Faculty';

function OfferingForm({ section, existing, close }: { section: AcademicChoice; existing?: Offering; close: () => void }) {
  const [version, setVersion] = useState<Curriculum | undefined>();
  const [offset, setOffset] = useState(0);
  const versions = useGroupQuery<Page<Curriculum>>(`/teaching/sections/${section.id}/curricula?offset=${offset}`, !existing);
  const write = useGroupWrite();
  return <FormDialog title={existing ? 'Manage course offering' : 'Create course offering'} close={close}
    submitLabel={existing ? 'Update offering' : 'Create offering'} submit={(values) => {
      const capacity = Number(formText(values, 'capacity'));
      return existing ? write(`/teaching/offerings/${existing.id}`, 'PATCH', {
        capacity, version: existing.version, registration_open: formText(values, 'status') === 'open',
      }) : write('/teaching/offerings', 'POST', {
        section_id: section.id, curriculum_id: version?.id, course_id: formText(values, 'course_id'), capacity,
      });
    }}>
    {existing ? <SelectField label="Registration" name="status" required defaultValue={existing.registration_open ? 'open' : 'closed'}
      options={[{ id: 'open', name: 'Open' }, { id: 'closed', name: 'Closed' }]} /> :
      <QueryView query={versions}>{(data) => <>
        <SelectField label="Curriculum version" value={version?.id ?? ''} required
          options={data.items.map((item) => ({ id: item.id, name: `${item.title} · Version ${item.version}` }))}
          onChange={(event) => setVersion(data.items.find((item) => item.id === event.target.value))} />
        <Pagination offset={offset} hasMore={data.has_more} onChange={(value) => { setOffset(value); setVersion(undefined); }} />
        <SelectField key={version?.id ?? 'none'} label="Course" name="course_id" required
          options={(version?.courses ?? []).map((item) => ({ id: item.course_id, name: `${item.code} · ${item.name}` }))} />
        {!data.items.length && <p>Publish a curriculum for this section’s regulation to create an offering.</p>}
      </>}</QueryView>}
    <Field label="Capacity" name="capacity" type="number" required defaultValue={existing?.capacity ?? 30}
      slotProps={{ htmlInput: { min: 1, max: 5000, step: 1 } }} />
  </FormDialog>;
}

function RegisterStudent({ offering, close }: { offering: Offering; close: () => void }) {
  const [q, setQ] = useState('');
  const [selected, setSelected] = useState('');
  const choices = useGroupQuery<StudentChoice[]>(`/teaching/offerings/${offering.id}/students${params({ q })}`);
  const write = useGroupWrite();
  return <FormDialog title="Register student for course" submitLabel="Register student" close={close} submit={() => {
    if (!selected) return Promise.reject(new Error('Choose a student from this section.'));
    return write(`/teaching/offerings/${offering.id}/registrations/${selected}`, 'PUT', { registered: true });
  }}>
    {offering.prerequisites.length > 0 && <p>Published passes required in {offering.prerequisites.map((rule) => rule.prerequisite_code).join(', ')}.</p>}
    {offering.equivalencies.length > 0 && <ul className="teaching-course-list">
      {offering.equivalencies.map((rule) => <li key={rule.source_course_id}>
        {rule.source_code} satisfies {offering.prerequisites.find((prerequisite) => prerequisite.prerequisite_course_id === rule.target_course_id)?.prerequisite_code}
      </li>)}
    </ul>}
    {offering.elective_basket && <p>{offering.elective_basket.name} · Maximum {offering.elective_basket.maximum_per_section} per student in this section</p>}
    <SearchField label="Find student by name or registration number" value={q} onChange={(value) => { setQ(value); setSelected(''); }} />
    <QueryView query={choices}>{(rows) => <SelectField label="Student" value={selected} required
      options={rows.map((row) => ({ id: row.id, name: `${row.registration_number} · ${row.name}` }))}
      onChange={(event) => setSelected(event.target.value)} />}</QueryView>
  </FormDialog>;
}

function Roster({ offering, active }: { offering: Offering; active: boolean }) {
  const [offset, setOffset] = useState(0);
  const [registering, setRegistering] = useState(false);
  const [withdrawing, setWithdrawing] = useState<Registration>();
  const roster = useGroupQuery<Page<Registration>>(`/teaching/offerings/${offering.id}/registrations?offset=${offset}`);
  const write = useGroupWrite();
  const canAdd = active && offering.registration_open && offering.registered_count < offering.capacity;
  return <>
    <div className="panel-heading">
      <div><h2>Roster · {offering.course.code}</h2><p>{offering.registered_count} of {offering.capacity} seats filled</p></div>
      <Button variant="contained" disabled={!canAdd} onClick={() => setRegistering(true)}>Register student</Button>
    </div>
    <QueryView query={roster}>{(data) => <>
      {data.items.length ? <div className="table-wrap"><table>
        <thead><tr><th>Registration number</th><th>Student</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>{data.items.map((item) => <tr key={item.id}>
          <td>{item.registration_number}</td><td>{item.name}</td>
          <td><StatusPill status={item.withdrawn_at ? 'withdrawn' : 'registered'} /></td>
          <td>{!item.withdrawn_at && <Button size="small" color="error" onClick={() => setWithdrawing(item)}>Withdraw</Button>}</td>
        </tr>)}</tbody>
      </table></div> : <Empty title="The course roster is empty" />}
      <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
    </>}</QueryView>
    {registering && <RegisterStudent offering={offering} close={() => setRegistering(false)} />}
    {withdrawing && <FormDialog title="Withdraw course registration" submitLabel="Withdraw student"
      close={() => setWithdrawing(undefined)}
      submit={() => write(`/teaching/offerings/${offering.id}/registrations/${withdrawing.id}`, 'PUT', { registered: false })}>
      <p>Withdraw {withdrawing.name} from {offering.course.name}?</p>
    </FormDialog>}
  </>;
}

function SectionOfferings({ section }: { section: AcademicChoice }) {
  const canPlan = useCan('academic.plan');
  const canRegister = useCan('academic.register');
  const canReadAttendance = useCan('attendance.read');
  const canReadAssessments = useCan('assessment.read');
  const canReadResults = useCan('assessment.results');
  const [offset, setOffset] = useState(0);
  const [editing, setEditing] = useState<Offering | null | undefined>();
  const [detail, setDetail] = useState<{ id: string; view: 'roster' | 'eligibility' | 'assessments' | 'course-results' | 'faculty' }>();
  const offerings = useGroupQuery<Page<Offering>>(`/teaching/sections/${section.id}/offerings?offset=${offset}`);
  return <>
    <div className="panel-heading"><div><h2>Section offerings</h2><p>Manage course seats and registration for this section.</p></div>
      {canPlan && section.active && <Button variant="contained" startIcon={<Add />} onClick={() => setEditing(null)}>Create offering</Button>}</div>
    <QueryView query={offerings}>{(data) => {
      const selected = data.items.find((item) => item.id === detail?.id);
      return <>
        {data.items.length ? <div className="table-wrap"><table>
          <thead><tr><th>Course</th><th>Credits</th><th>Seats filled</th><th>Registration</th><th>Actions</th></tr></thead>
          <tbody>{data.items.map((item) => <tr key={item.id}>
            <td><strong>{item.course.code}</strong><small className="table-subtitle">{item.course.name}</small>
              {item.elective_basket && <small className="table-subtitle">{item.elective_basket.name}</small>}</td>
            <td>{item.course.credits}</td><td>{item.registered_count} / {item.capacity}</td>
            <td><StatusPill status={item.registration_open ? 'open' : 'closed'} /></td>
            <td>{canRegister && <Button size="small" onClick={() => setDetail({ id: item.id, view: 'roster' })}>Roster</Button>}
              {canReadAttendance && <Button size="small" onClick={() => setDetail({ id: item.id, view: 'eligibility' })}>Attendance eligibility</Button>}
              {(canReadAssessments || canReadResults) && <Button size="small" onClick={() => setDetail({ id: item.id, view: 'assessments' })}>
                {canReadAssessments ? 'Assessments' : 'Published results'}
              </Button>}
              {(canReadAssessments || canReadResults) && <Button size="small" onClick={() => setDetail({ id: item.id, view: 'course-results' })}>
                Course results
              </Button>}
              <Button size="small" onClick={() => setDetail({ id: item.id, view: 'faculty' })}>Faculty allocations</Button>
              {canPlan && (section.active || item.registration_open) && <Button size="small" onClick={() => setEditing(item)}>Manage</Button>}</td>
          </tr>)}</tbody>
        </table></div> : <Empty title="No course offerings in this section" />}
        <Pagination offset={offset} hasMore={data.has_more} onChange={(value) => { setOffset(value); setDetail(undefined); }} />
        {selected && detail?.view === 'roster' && canRegister && <Roster key={selected.id} offering={selected} active={section.active} />}
        {selected && detail?.view === 'faculty' && <FacultyAllocations key={selected.id} offering={selected} active={section.active} />}
        {selected && detail?.view === 'eligibility' && canReadAttendance && <Eligibility key={selected.id} offering={selected} active={section.active} />}
        {selected && detail?.view === 'assessments' && (canReadAssessments || canReadResults) &&
          <AssessmentList key={selected.id} offering={selected} active={section.active} />}
        {selected && detail?.view === 'course-results' && (canReadAssessments || canReadResults) &&
          <CourseResultList key={selected.id} offering={selected} active={section.active} />}
      </>;
    }}</QueryView>
    {editing !== undefined && <OfferingForm section={section} existing={editing ?? undefined} close={() => {
      setEditing(undefined);
    }} />}
  </>;
}

export function Offerings() {
  const [section, setSection] = useState<AcademicChoice | null>(null);
  return <>
    <AcademicPicker kind="section" selected={section} select={setSection} />
    {section ? <SectionOfferings key={section.id} section={section} /> : <Empty title="Choose an academic section" />}
  </>;
}

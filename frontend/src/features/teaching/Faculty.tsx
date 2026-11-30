import { useState } from 'react';
import { Button } from '@mui/material';
import Add from '@mui/icons-material/Add';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import { Empty, Field, FormDialog, Pagination, QueryView, SearchField, SelectField, StatusPill, formText, formatDate } from '../../components/ui';
import { params } from '../../services/api';
import type { Page } from '../../services/types';
import type { AcademicChoice, Offering } from './model';
import { FacultyPlanning } from './FacultyPlanning';

type FacultyMember = AcademicChoice & { department_id: string; staff_number: string; version: number };
type FacultyAllocation = {
  id: string; faculty_id: string; staff_number: string; faculty_name: string; role: 'lead' | 'assistant';
  starts_on: string; ends_on: string; version: number; cancelled_at: string | null;
};
type AllocationPage = Page<FacultyAllocation> & { term_starts_on: string; term_ends_on: string };
type AllocationDialog = { change: 'end' | 'cancel'; allocation: FacultyAllocation };

function FacultyEditor({ department, faculty, close }: { department: AcademicChoice; faculty: FacultyMember | null; close: () => void }) {
  const write = useGroupWrite();
  return <FormDialog title={faculty ? 'Edit faculty member' : 'Add faculty member'}
    submitLabel={faculty ? 'Save changes' : 'Add faculty member'} close={close} submit={(values) => {
      const name = formText(values, 'name');
      return faculty ? write(`/faculty/${faculty.id}`, 'PATCH', {
        name, version: faculty.version, active: formText(values, 'status') === 'active',
      }) : write('/faculty', 'POST', { name, department_id: department.id, staff_number: formText(values, 'staff_number') });
    }}>
    <Field label="Faculty name" name="name" defaultValue={faculty?.name ?? ''} required slotProps={{ htmlInput: { maxLength: 180 } }} />
    {faculty ? <SelectField label="Faculty status" name="status" required defaultValue={faculty.active ? 'active' : 'suspended'}
      options={[{ id: 'active', name: 'Active' }, { id: 'suspended', name: 'Suspended' }]} /> :
      <Field label="Staff number" name="staff_number" required slotProps={{ htmlInput: { maxLength: 32 } }} />}
  </FormDialog>;
}

function DepartmentFaculty({ department }: { department: AcademicChoice }) {
  const canPlan = useCan('academic.plan');
  const [q, setQ] = useState('');
  const [offset, setOffset] = useState(0);
  const [editing, setEditing] = useState<FacultyMember | null>();
  const [planningId, setPlanningId] = useState('');
  const faculty = useGroupQuery<Page<FacultyMember>>(`/faculty${params({ department_id: department.id, q, offset })}`);
  return <>
    <div className="panel-heading">
      <h2>Faculty directory</h2>
      {canPlan && department.active && <Button variant="contained" startIcon={<Add />}
        onClick={() => setEditing(null)}>Add faculty member</Button>}
    </div>
    <div className="filters"><SearchField label="Find a faculty member" value={q} onChange={(value) => { setQ(value); setOffset(0); }} /></div>
    <QueryView query={faculty}>{(page) => {
      const selected = page.items.find((item) => item.id === planningId);
      return <>
      {page.items.length ? <div className="table-wrap"><table>
        <thead><tr><th>Faculty name</th><th>Staff number</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>{page.items.map((item) => <tr key={item.id}>
          <td>{item.name}</td><td>{item.staff_number}</td><td><StatusPill status={item.active ? 'active' : 'suspended'} /></td>
          <td><Button size="small" aria-expanded={item.id === planningId}
            onClick={() => setPlanningId(item.id === planningId ? '' : item.id)}>Availability and workload</Button>
            {canPlan && <Button size="small" onClick={() => setEditing(item)}>Edit faculty</Button>}</td>
        </tr>)}</tbody>
      </table></div> : <Empty title="No matching faculty members" />}
      <Pagination offset={offset} hasMore={page.has_more} onChange={(value) => { setOffset(value); setPlanningId(''); }} />
      {selected && <FacultyPlanning key={selected.id} faculty={selected} active={selected.active && department.active} />}
    </>; }}</QueryView>
    {editing !== undefined && <FacultyEditor department={department} faculty={editing} close={() => setEditing(undefined)} />}
  </>;
}

export function FacultyDirectory() {
  const [q, setQ] = useState('');
  const [department, setDepartment] = useState<AcademicChoice>();
  const departments = useGroupQuery<AcademicChoice[]>(`/faculty/departments${params({ q })}`);
  return <>
    <div className="filters">
      <SearchField label="Find a department" value={q} onChange={setQ} />
      <QueryView query={departments}>{(items) => {
        const choices = department && !items.some((item) => item.id === department.id) ? [department, ...items] : items;
        return <SelectField label="Department" options={choices} value={department?.id ?? ''}
          onChange={(event) => setDepartment(choices.find((item) => item.id === event.target.value))} />;
      }}</QueryView>
    </div>
    {department ? <DepartmentFaculty key={department.id} department={department} /> : <Empty title="Choose a department" />}
  </>;
}

const roles = [{ id: 'lead', name: 'Lead instructor' }, { id: 'assistant', name: 'Co-instructor' }];

function AllocationEditor({ base, term, close }: { base: string; term: AllocationPage; close: () => void }) {
  const [q, setQ] = useState('');
  const [selected, setSelected] = useState('');
  const choices = useGroupQuery<FacultyMember[]>(`${base}/choices${params({ q })}`);
  const write = useGroupWrite();
  const dateProps = { inputLabel: { shrink: true }, htmlInput: { min: term.term_starts_on, max: term.term_ends_on } };
  return <FormDialog title="Allocate faculty" submitLabel="Allocate faculty" close={close} submit={(values) => write(base, 'POST', {
    faculty_id: selected, role: formText(values, 'role'), starts_on: formText(values, 'starts_on'), ends_on: formText(values, 'ends_on'),
  })}>
    <SearchField label="Find faculty by name or staff number" value={q} onChange={(value) => { setQ(value); setSelected(''); }} />
    <QueryView query={choices}>{(rows) => <SelectField label="Faculty member" value={selected} required
      options={rows.map((item) => ({ id: item.id, name: `${item.staff_number} · ${item.name}` }))}
      onChange={(event) => setSelected(event.target.value)} />}</QueryView>
    <SelectField label="Teaching role" name="role" defaultValue="lead" required options={roles} />
    <Field label="Allocation start date" name="starts_on" type="date" defaultValue={term.term_starts_on} required slotProps={dateProps} />
    <Field label="Allocation end date" name="ends_on" type="date" defaultValue={term.term_ends_on} required slotProps={dateProps} />
  </FormDialog>;
}

export function FacultyAllocations({ offering, active }: { offering: Offering; active: boolean }) {
  const canPlan = useCan('academic.plan');
  const write = useGroupWrite();
  const [offset, setOffset] = useState(0);
  const [adding, setAdding] = useState(false);
  const [changing, setChanging] = useState<AllocationDialog>();
  const base = `/faculty/offerings/${offering.id}`;
  const allocations = useGroupQuery<AllocationPage>(`${base}${params({ offset })}`);
  return <QueryView query={allocations}>{(data) => <>
    <div className="panel-heading"><h2>Faculty allocations · {offering.course.code}</h2>
      {canPlan && active && <Button variant="contained" startIcon={<Add />} onClick={() => setAdding(true)}>Allocate faculty</Button>}
    </div>
    {data.items.length ? <div className="table-wrap"><table>
      <thead><tr><th>Faculty</th><th>Teaching role</th><th>Allocation dates</th><th>Status</th>{canPlan && <th>Actions</th>}</tr></thead>
      <tbody>{data.items.map((item) => <tr key={item.id}>
        <td>{item.faculty_name}<small className="table-subtitle">{item.staff_number}</small></td>
        <td>{roles.find(({ id }) => id === item.role)?.name}</td>
        <td>{formatDate(item.starts_on)} – {formatDate(item.ends_on)}</td>
        <td><StatusPill status={item.cancelled_at ? 'cancelled' : 'allocated'} /></td>
        {canPlan && <td>{!item.cancelled_at && <>
          {item.starts_on < item.ends_on && <Button size="small" onClick={() => setChanging({ change: 'end', allocation: item })}>End allocation</Button>}
          <Button size="small" color="error" onClick={() => setChanging({ change: 'cancel', allocation: item })}>Cancel allocation</Button>
        </>}</td>}
      </tr>)}</tbody>
    </table></div> : <Empty title="No faculty allocations for this offering" />}
    <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
    {adding && <AllocationEditor base={base} term={data} close={() => { setAdding(false); setOffset(0); }} />}
    {changing && <FormDialog title={`${changing.change === 'end' ? 'End' : 'Cancel'} allocation`}
      submitLabel={changing.change === 'end' ? 'End allocation' : 'Cancel allocation'} close={() => setChanging(undefined)}
      submit={(form) => write(`${base}/${changing.allocation.id}/${changing.change}`, 'POST', {
        version: changing.allocation.version, reason: formText(form, 'reason'),
        ...(changing.change === 'end' ? { ends_on: formText(form, 'ends_on') } : {}),
      })}>
      <p>{changing.allocation.faculty_name}</p>
      {changing.change === 'end' && <Field label="Last allocated date" name="ends_on" type="date" required
        slotProps={{ inputLabel: { shrink: true }, htmlInput: { min: changing.allocation.starts_on, max: changing.allocation.ends_on } }} />}
      <Field label="Reason" name="reason" multiline required slotProps={{ htmlInput: { minLength: 3, maxLength: 600 } }} />
    </FormDialog>}
  </>}</QueryView>;
}

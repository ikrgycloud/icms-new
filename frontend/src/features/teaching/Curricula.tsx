import { useState } from 'react';
import { Button, Checkbox, FormControlLabel } from '@mui/material';
import Add from '@mui/icons-material/Add';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import { Empty, Field, FormDialog, Pagination, QueryView, SearchField, formText, formatDate } from '../../components/ui';
import { params } from '../../services/api';
import type { Page } from '../../services/types';
import type { AcademicChoice, CatalogCourse, Curriculum } from './model';
import { AcademicPicker } from './AcademicPicker';

function PublishCurriculum({ regulation, latest, close }: { regulation: AcademicChoice; latest?: Curriculum; close: () => void }) {
  const [selected, setSelected] = useState(() => new Map<string, { label: string; required: boolean }>(
    latest?.courses.map((course) => [course.course_id, { label: course.code + ' · ' + course.name, required: course.required }]) ?? [],
  ));
  const [offset, setOffset] = useState(0);
  const [q, setQ] = useState('');
  const write = useGroupWrite();
  const courses = useGroupQuery<Page<CatalogCourse>>(`/teaching/catalog${params({ regulation_id: regulation.id, q, offset })}`);

  function toggle(course: CatalogCourse) {
    setSelected((current) => {
      const next = new Map(current);
      if (next.has(course.id)) next.delete(course.id);
      else next.set(course.id, { label: course.code + ' · ' + course.name, required: true });
      return next;
    });
  }

  return <FormDialog title="Publish curriculum" submitLabel="Publish version" close={close} submit={(values) => {
    if (!selected.size) return Promise.reject(new Error('Select at least one course.'));
    return write('/teaching/curricula', 'POST', {
      regulation_id: regulation.id, title: formText(values, 'title'), expected_version: latest?.version ?? 0,
      courses: Array.from(selected, ([course_id, item]) => ({ course_id, required: item.required })),
    });
  }}>
    <Field label="Curriculum title" name="title" defaultValue={latest?.title ?? ''} required slotProps={{ htmlInput: { maxLength: 160 } }} />
    <SearchField label="Search the course catalog" value={q} onChange={(value) => { setQ(value); setOffset(0); }} />
    <QueryView query={courses}>{(data) => <>
      <div className="teaching-selection">
        {data.items.length ? data.items.map((course) =>
          <FormControlLabel key={course.id} label={`${course.code} · ${course.name} (${course.credits} credits)`}
            control={<Checkbox size="small" checked={selected.has(course.id)} onChange={() => toggle(course)} />} />) :
          <Empty title="No active courses match this search" />}
      </div>
      <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
    </>}</QueryView>
    {selected.size > 0 && <fieldset className="teaching-selection">
      <legend>Selected courses ({selected.size})</legend>
      {Array.from(selected, ([id, item]) => <div key={id} className="teaching-selected-item">
        <span>{item.label}</span>
        <FormControlLabel label="Required" control={<Checkbox size="small" checked={item.required}
          slotProps={{ input: { 'aria-label': `Required ${item.label}` } }}
          onChange={(_, required) => setSelected((current) => new Map(current).set(id, { ...item, required }))} />} />
        <Button size="small" aria-label={`Remove ${item.label}`} onClick={() => setSelected((current) => {
          const next = new Map(current); next.delete(id); return next;
        })}>Remove</Button>
      </div>)}
    </fieldset>}
  </FormDialog>;
}

function RegulationCurricula({ regulation }: { regulation: AcademicChoice }) {
  const canPlan = useCan('academic.plan');
  const [offset, setOffset] = useState(0);
  const [publishing, setPublishing] = useState(false);
  const base = `/teaching/curricula${params({ regulation_id: regulation.id })}`;
  const current = useGroupQuery<Page<Curriculum>>(base);
  const page = useGroupQuery<Page<Curriculum>>(`${base}&offset=${offset}`, offset > 0);
  return <>
    <div className="panel-heading">
      <div><h2>Published curricula</h2><p>Each version keeps the course names, credits and requirements as published.</p></div>
      {canPlan && regulation.active && current.isSuccess && <Button variant="contained" startIcon={<Add />} onClick={() => setPublishing(true)}>Publish curriculum</Button>}
    </div>
    <QueryView query={offset === 0 ? current : page}>{(rows) => <>
      {rows.items.length ? <div className="table-wrap">
        <table><thead><tr><th>Curriculum</th><th>Version</th><th>Published</th><th>Courses</th></tr></thead>
          <tbody>{rows.items.map((row) => <tr key={row.id}><td><strong>{row.title}</strong></td>
            <td>Version {row.version}</td><td>{formatDate(row.published_at)}</td>
            <td><details><summary>{row.courses.length} courses</summary><ul className="teaching-course-list">
              {row.courses.map((course) => <li key={course.course_id}>
                {course.code} · {course.name} · {course.credits} credits · {course.required ? 'Required' : 'Elective'}
              </li>)}
            </ul></details></td>
          </tr>)}</tbody>
        </table>
      </div> : <Empty title="No curricula have been published" />}
      <Pagination offset={offset} hasMore={rows.has_more} onChange={setOffset} />
    </>}</QueryView>
    {publishing && <PublishCurriculum regulation={regulation} latest={current.data?.items[0]} close={() => {
      setPublishing(false); setOffset(0);
    }} />}
  </>;
}

export function Curricula() {
  const [regulation, setRegulation] = useState<AcademicChoice | null>(null);
  return <>
    <AcademicPicker kind="regulation" selected={regulation} select={setRegulation} />
    {regulation ? <RegulationCurricula key={regulation.id} regulation={regulation} /> :
      <Empty title="Choose an academic regulation" message="Curricula are published for a program under an academic regulation." />}
  </>;
}

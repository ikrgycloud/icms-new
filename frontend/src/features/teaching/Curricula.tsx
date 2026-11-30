import { useState } from 'react';
import { Button, Checkbox, FormControlLabel } from '@mui/material';
import Add from '@mui/icons-material/Add';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import { Empty, Field, FormDialog, Pagination, QueryView, SearchField, SelectField, formText, formatDate } from '../../components/ui';
import { params } from '../../services/api';
import type { Page } from '../../services/types';
import type { AcademicChoice, CatalogCourse, Curriculum, Equivalency, Prerequisite } from './model';
import { AcademicPicker } from './AcademicPicker';
import { ElectiveBasketEditor, type BasketDraft } from './ElectiveBasketEditor';
import { EquivalencyEditor } from './EquivalencyEditor';

type Selection = { label: string; required: boolean; prerequisiteIds: string[] };

function groupedRules(rules: Prerequisite[]) {
  const grouped = new Map<string, Prerequisite[]>();
  for (const rule of rules) {
    const existing = grouped.get(rule.course_id);
    if (existing) existing.push(rule);
    else grouped.set(rule.course_id, [rule]);
  }
  return grouped;
}

function PublishCurriculum({ regulation, latest, close }: { regulation: AcademicChoice; latest?: Curriculum; close: () => void }) {
  const [selected, setSelected] = useState(() => {
    const rules = groupedRules(latest?.prerequisites ?? []);
    return new Map<string, Selection>(latest?.courses.map((course) => [course.course_id, {
      label: `${course.code} · ${course.name}`, required: course.required,
      prerequisiteIds: (rules.get(course.course_id) ?? []).map((rule) => rule.prerequisite_course_id),
    }]) ?? []);
  });
  const [baskets, setBaskets] = useState<BasketDraft[]>(() => (latest?.elective_baskets ?? []).map((basket) => ({
    ...basket,
    minimum_passes: String(basket.minimum_passes), maximum_per_section: String(basket.maximum_per_section),
  })));
  const [equivalencies, setEquivalencies] = useState<Equivalency[]>(latest?.equivalencies ?? []);
  const [offset, setOffset] = useState(0);
  const [q, setQ] = useState('');
  const [subject, setSubject] = useState('');
  const [prerequisite, setPrerequisite] = useState('');
  const write = useGroupWrite();
  const courses = useGroupQuery<Page<CatalogCourse>>(`/teaching/catalog${params({ regulation_id: regulation.id, q, offset })}`);

  function detachFromBasket(id: string) {
    setBaskets((current) => current.map((item) => ({ ...item, course_ids: item.course_ids.filter((course) => course !== id) })));
  }

  function removeCourse(id: string) {
    setSelected((current) => {
      const next = new Map(current);
      next.delete(id);
      for (const [key, item] of next) {
        if (item.prerequisiteIds.includes(id)) next.set(key, { ...item, prerequisiteIds: item.prerequisiteIds.filter((value) => value !== id) });
      }
      return next;
    });
    detachFromBasket(id);
    setEquivalencies((current) => current.filter((rule) => rule.target_course_id !== id));
    if (subject === id) setSubject('');
    if (prerequisite === id || subject === id) setPrerequisite('');
  }

  function toggle(course: CatalogCourse) {
    if (selected.has(course.id)) removeCourse(course.id);
    else {
      setSelected((current) => new Map(current).set(course.id, {
        label: `${course.code} · ${course.name}`, required: true, prerequisiteIds: [],
      }));
      setEquivalencies((current) => current.filter((rule) => rule.source_course_id !== course.id));
    }
  }

  function editPrerequisite(course: string, required: string, add: boolean) {
    setSelected((current) => {
      const item = current.get(course);
      if (!item || !current.has(required)) return current;
      const prerequisiteIds = item.prerequisiteIds.filter((id) => id !== required);
      if (add) prerequisiteIds.push(required);
      return new Map(current).set(course, { ...item, prerequisiteIds });
    });
    setPrerequisite('');
  }

  const selectedOptions = Array.from(selected, ([id, item]) => ({ id, name: item.label }));
  const electiveOptions = selectedOptions.filter(({ id }) => !selected.get(id)?.required);

  return <FormDialog title="Publish curriculum" submitLabel="Publish version" close={close} submit={(values) => {
    if (!selected.size) return Promise.reject(new Error('Select at least one course.'));
    return write('/teaching/curricula', 'POST', {
      regulation_id: regulation.id, title: formText(values, 'title'), expected_version: latest?.version ?? 0,
      courses: Array.from(selected, ([course_id, item]) => ({
        course_id, required: item.required, prerequisite_course_ids: item.prerequisiteIds,
      })),
      elective_baskets: baskets.map(({ name, minimum_passes, maximum_per_section, course_ids }) => ({
        name, minimum_passes: Number(minimum_passes), maximum_per_section: Number(maximum_per_section), course_ids,
      })),
      equivalencies: equivalencies.map(({ source_course_id, target_course_id }) => ({ source_course_id, target_course_id })),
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
        <div><span>{item.label}</span>
          {item.prerequisiteIds.length > 0 && <ul className="teaching-course-list">
            {item.prerequisiteIds.map((required) => <li key={required}>
              {selected.get(required)?.label}
              <Button size="small" aria-label={`Remove prerequisite ${selected.get(required)?.label}`}
                onClick={() => editPrerequisite(id, required, false)}>Remove prerequisite</Button>
            </li>)}
          </ul>}
        </div>
        <FormControlLabel label="Required" control={<Checkbox size="small" checked={item.required}
          slotProps={{ input: { 'aria-label': `Required ${item.label}` } }}
          onChange={(_, required) => {
            setSelected((current) => new Map(current).set(id, { ...item, required }));
            if (required) detachFromBasket(id);
          }} />} />
        <Button size="small" aria-label={`Remove ${item.label}`} onClick={() => removeCourse(id)}>Remove</Button>
      </div>)}
    </fieldset>}
    {selected.size > 1 && <fieldset className="teaching-selection">
      <legend>Prerequisites</legend>
      <SelectField label="Course needing a prerequisite" value={subject} options={selectedOptions}
        onChange={(event) => { setSubject(event.target.value); setPrerequisite(''); }} />
      <SelectField label="Prerequisite course" value={prerequisite} disabled={!subject}
        options={selectedOptions.filter((course) => course.id !== subject && !selected.get(subject)?.prerequisiteIds.includes(course.id))}
        onChange={(event) => setPrerequisite(event.target.value)} />
      <Button size="small" disabled={!subject || !prerequisite} onClick={() => editPrerequisite(subject, prerequisite, true)}>Add prerequisite</Button>
    </fieldset>}
    {(electiveOptions.length >= 2 || baskets.length > 0) && <ElectiveBasketEditor baskets={baskets} electives={electiveOptions} save={setBaskets} />}
    {selected.size > 0 && <EquivalencyEditor regulation={regulation} courses={selectedOptions}
      rules={equivalencies} save={setEquivalencies} />}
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
          <tbody>{rows.items.map((row) => {
            const rules = groupedRules(row.prerequisites);
            return <tr key={row.id}><td><strong>{row.title}</strong></td>
            <td>Version {row.version}</td><td>{formatDate(row.published_at)}</td>
            <td><details><summary>{row.courses.length} courses</summary><ul className="teaching-course-list">
              {row.courses.map((course) => <li key={course.course_id}>
                {course.code} · {course.name} · {course.credits} credits · {course.required ? 'Required' : 'Elective'}
                {rules.has(course.course_id) && <small className="table-subtitle">Requires {rules.get(course.course_id)?.map((rule) => rule.prerequisite_code).join(', ')}</small>}
                {row.equivalencies.filter((rule) => rule.target_course_id === course.course_id).map((rule) =>
                  <small key={rule.source_course_id} className="table-subtitle">Equivalent course {rule.source_code} · {rule.source_name} · {rule.source_program}</small>)}
              </li>)}
            </ul>
              {row.elective_baskets.map((basket) => <div key={basket.id} className="teaching-course-list">
                <strong>{basket.name}</strong>
                <p>{basket.minimum_passes} passes for graduation · {basket.maximum_per_section} choices per section</p>
                <p>{row.courses.filter((course) => basket.course_ids.includes(course.course_id)).map((course) => course.code).join(', ')}</p>
              </div>)}
            </details></td>
          </tr>})}</tbody>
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

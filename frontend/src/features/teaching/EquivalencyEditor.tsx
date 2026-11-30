import { useState } from 'react';
import { Button } from '@mui/material';
import { useGroupQuery } from '../../app/workspace';
import { Empty, Pagination, QueryView, SearchField, SelectField } from '../../components/ui';
import { params } from '../../services/api';
import type { Named, Page } from '../../services/types';
import type { AcademicChoice, Equivalency, EquivalencyCourse } from './model';

export function EquivalencyEditor({ regulation, courses, rules, save }: {
  regulation: AcademicChoice;
  courses: Named[];
  rules: Equivalency[];
  save: (value: Equivalency[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState('');
  const [offset, setOffset] = useState(0);
  const [target, setTarget] = useState('');
  const [source, setSource] = useState('');
  const candidates = useGroupQuery<Page<EquivalencyCourse>>(`/teaching/equivalency-catalog${params({ regulation_id: regulation.id, q, offset })}`, open);
  const used = new Set([...courses.map((course) => course.id), ...rules.map((rule) => rule.source_course_id)]);

  return <fieldset className="teaching-selection">
    <legend>Course equivalencies</legend>
    {rules.length > 0 && <ul className="teaching-course-list">
      {rules.map((rule) => <li key={rule.source_course_id}>
        {rule.source_code} · {rule.source_name} satisfies {courses.find((course) => course.id === rule.target_course_id)?.name}
        <Button size="small" aria-label={`Remove equivalency for ${rule.source_code}`}
          onClick={() => save(rules.filter((item) => item.source_course_id !== rule.source_course_id))}>Remove</Button>
      </li>)}
    </ul>}
    {open ? <>
      <SelectField label="Course fulfilled by equivalency" value={courses.some((course) => course.id === target) ? target : ''}
        options={courses} onChange={(event) => setTarget(event.target.value)} />
      <SearchField label="Find a prior course" value={q} onChange={(value) => { setQ(value); setOffset(0); setSource(''); }} />
      <QueryView query={candidates}>{(page) => {
        const available = page.items.filter((course) => !used.has(course.id));
        const chosen = available.find((course) => course.id === source);
        return <>
          {available.length ? <SelectField label="Prior course" value={chosen?.id ?? ''}
            options={available.map((course) => ({ id: course.id, name: `${course.code} · ${course.name} · ${course.program}${course.active ? '' : ' · Suspended'}` }))}
            onChange={(event) => setSource(event.target.value)} /> : <Empty title="No eligible prior courses on this page" />}
          <Pagination offset={offset} hasMore={page.has_more} onChange={(value) => { setOffset(value); setSource(''); }} />
          <Button size="small" disabled={!courses.some((course) => course.id === target) || !chosen} onClick={() => {
            if (!chosen) return;
            save([...rules, {
              source_course_id: chosen.id, target_course_id: target, source_code: chosen.code,
              source_name: chosen.name, source_program: chosen.program,
            }]);
            setOpen(false); setSource('');
          }}>Add equivalency</Button>
        </>;
      }}</QueryView>
      <Button size="small" onClick={() => setOpen(false)}>Close equivalency editor</Button>
    </> : <Button size="small" onClick={() => setOpen(true)}>Choose an equivalent course</Button>}
  </fieldset>;
}

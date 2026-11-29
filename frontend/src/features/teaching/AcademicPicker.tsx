import { useState } from 'react';
import { useGroupQuery } from '../../app/workspace';
import { QueryView, SearchField, SelectField } from '../../components/ui';
import { params } from '../../services/api';
import type { AcademicChoice } from './model';

export function AcademicPicker({ kind, selected, select }: {
  kind: 'regulation' | 'section'; selected: AcademicChoice | null; select: (choice: AcademicChoice | null) => void;
}) {
  const [q, setQ] = useState('');
  const records = useGroupQuery<AcademicChoice[]>(`/teaching/choices/${kind}${params({ q })}`);
  const label = kind === 'regulation' ? 'Academic regulation' : 'Academic section';
  return <div className="filters">
    <SearchField label={kind === 'regulation' ? 'Find a regulation or program' : 'Find a section or program'} value={q} onChange={setQ} />
    <QueryView query={records}>{(rows) => {
      const options = selected && !rows.some((row) => row.id === selected.id) ? [selected, ...rows] : rows;
      return <SelectField label={label} options={options.map((row) => ({
        id: row.id, name: row.active ? row.name : `${row.name} (suspended)`,
      }))} value={selected?.id ?? ''} onChange={(event) => select(options.find((row) => row.id === event.target.value) ?? null)} />;
    }}</QueryView>
  </div>;
}

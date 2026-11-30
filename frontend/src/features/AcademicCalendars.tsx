import { useRef, useState } from 'react';
import { Button } from '@mui/material';
import Add from '@mui/icons-material/Add';
import { useCan, useGroupQuery, useGroupWrite } from '../app/workspace';
import { Empty, Field, FormDialog, PageHeading, QueryView, SearchField, SelectField, formatDate } from '../components/ui';
import { params } from '../services/api';
import type { AcademicChoice } from './teaching/model';

const kinds = [
  { id: 'event', name: 'Event' }, { id: 'holiday', name: 'Holiday' }, { id: 'milestone', name: 'Academic milestone' },
  { id: 'registration', name: 'Registration window' }, { id: 'examination', name: 'Examination window' },
];

type Entry = { kind: string; title: string; starts_on: string; ends_on: string; notes: string | null };
type DraftEntry = Entry & { key: number };
type YearCalendar = {
  year_id: string; year_name: string; year_starts_on: string; year_ends_on: string; active: boolean; latest_version: number;
  publication: { version: number; starts_on: string; ends_on: string; published_at: string; entries: Entry[] } | null;
};

function CalendarEntries({ entries }: { entries: Entry[] }) {
  const [kind, setKind] = useState('');
  const items = kind ? entries.filter((item) => item.kind === kind) : entries;
  return <>
    {entries.length > 0 && <div className="filters">
      <SelectField label="Entry type" placeholder="All entry types" value={kind}
        options={kinds} onChange={(event) => setKind(event.target.value)} />
    </div>}
    {items.length ? <div className="table-wrap"><table>
      <thead><tr><th>Entry</th><th>Type</th><th>Dates</th></tr></thead>
      <tbody>{items.map((item) => <tr key={`${item.kind}:${item.title}:${item.starts_on}:${item.ends_on}`}>
        <td><strong>{item.title}</strong>{item.notes && <small className="table-subtitle">{item.notes}</small>}</td>
        <td>{kinds.find((type) => type.id === item.kind)?.name}</td>
        <td>{formatDate(item.starts_on)}{item.starts_on !== item.ends_on && ` – ${formatDate(item.ends_on)}`}</td>
      </tr>)}</tbody>
    </table></div> : <Empty title="No entries for this calendar view" />}
  </>;
}

function CalendarEditor({ calendar, close }: { calendar: YearCalendar; close: () => void }) {
  const [entries, setEntries] = useState<DraftEntry[]>(() => (calendar.publication?.entries ?? []).map((entry, key) => ({ ...entry, key })));
  const nextKey = useRef(entries.length);
  const write = useGroupWrite();
  function update(key: number, change: Partial<Entry>) {
    setEntries((current) => current.map((item) => item.key === key ? { ...item, ...change } : item));
  }
  const bounds = { min: calendar.year_starts_on, max: calendar.year_ends_on };
  return <FormDialog title="Publish academic calendar" submitLabel="Publish version" close={close} submit={() =>
    write(`/academic-calendars/years/${calendar.year_id}`, 'POST', {
      expected_version: calendar.latest_version,
      entries: entries.map(({ kind, title, starts_on, ends_on, notes }) => ({ kind, title, starts_on, ends_on, notes: notes?.trim() || null })),
    })}>
    {entries.map((entry, index) => <fieldset className="teaching-selection" key={entry.key}>
      <legend>{entry.title || `Calendar entry ${index + 1}`}</legend>
      <Field label="Entry title" value={entry.title} onChange={(event) => update(entry.key, { title: event.target.value })}
        required slotProps={{ htmlInput: { maxLength: 160 } }} />
      <SelectField label="Type" value={entry.kind} options={kinds} required
        onChange={(event) => update(entry.key, { kind: event.target.value })} />
      <Field label="Start date" type="date" value={entry.starts_on} required
        slotProps={{ htmlInput: bounds, inputLabel: { shrink: true } }}
        onChange={(event) => update(entry.key, { starts_on: event.target.value })} />
      <Field label="End date" type="date" value={entry.ends_on} required
        slotProps={{ htmlInput: { ...bounds, min: entry.starts_on || bounds.min }, inputLabel: { shrink: true } }}
        onChange={(event) => update(entry.key, { ends_on: event.target.value })} />
      <Field label="Notes" value={entry.notes ?? ''} onChange={(event) => update(entry.key, { notes: event.target.value })}
        multiline slotProps={{ htmlInput: { maxLength: 600 } }} />
      <Button size="small" aria-label={`Remove ${entry.title || `entry ${index + 1}`}`}
        onClick={() => setEntries((current) => current.filter((item) => item.key !== entry.key))}>Remove entry</Button>
    </fieldset>)}
    <Button startIcon={<Add />} disabled={entries.length >= 200} onClick={() => setEntries([...entries, {
      key: nextKey.current++, kind: 'event', title: '', starts_on: '', ends_on: '', notes: null,
    }])}>Add calendar entry</Button>
  </FormDialog>;
}

function CalendarVersion({ year }: { year: AcademicChoice }) {
  const canPublish = useCan('academic.plan');
  const [version, setVersion] = useState<number>();
  const [editing, setEditing] = useState(false);
  const calendar = useGroupQuery<YearCalendar>(`/academic-calendars/years/${year.id}${params({ version })}`);
  return <QueryView query={calendar}>{(data) => <>
    <div className="panel-heading">
      <div><h2>{data.year_name}</h2><p>{formatDate(data.year_starts_on)} – {formatDate(data.year_ends_on)}</p></div>
      {canPublish && data.active && !version && <Button variant="contained" startIcon={<Add />}
        onClick={() => setEditing(true)}>Publish calendar</Button>}
    </div>
    {data.publication ? <>
      <div className="panel-heading">
        <p>Version {data.publication.version} · Published {formatDate(data.publication.published_at)}</p>
        {data.latest_version > 1 && <div className="panel-actions">
          <Button disabled={data.publication.version <= 1} onClick={() => setVersion(data.publication!.version - 1)}>Previous version</Button>
          <Button disabled={data.publication.version === data.latest_version}
            onClick={() => setVersion(data.publication!.version + 1 === data.latest_version ? undefined : data.publication!.version + 1)}>Next version</Button>
        </div>}
      </div>
      <CalendarEntries entries={data.publication.entries} />
    </> : <Empty title="No calendar has been published for this academic year" />}
    {editing && <CalendarEditor calendar={data} close={() => setEditing(false)} />}
  </>}</QueryView>;
}

export function SectionAcademicCalendar({ sectionId }: { sectionId: string }) {
  const calendar = useGroupQuery<YearCalendar>(`/academic-calendars/sections/${sectionId}`);
  return <section aria-labelledby="section-academic-calendar">
    <h3 id="section-academic-calendar">Published calendar dates for this semester</h3>
    <QueryView query={calendar}>{(data) => data.publication ? <CalendarEntries entries={data.publication.entries} /> :
      <Empty title="No calendar has been published for this section" />}</QueryView>
  </section>;
}

export function AcademicCalendars() {
  const [q, setQ] = useState('');
  const [year, setYear] = useState<AcademicChoice>();
  const options = useGroupQuery<AcademicChoice[]>(`/academic-calendars/years${params({ q })}`);
  return <>
    <PageHeading title="Academic calendars" />
    <section className="panel">
      <div className="filters">
        <SearchField label="Find an academic year" value={q} onChange={setQ} />
        <QueryView query={options}>{(rows) => {
          const choices = year && !rows.some((choice) => choice.id === year.id) ? [year, ...rows] : rows;
          return <SelectField label="Academic year" options={choices} value={year?.id ?? ''}
            onChange={(event) => setYear(choices.find((choice) => choice.id === event.target.value))} />;
        }}</QueryView>
      </div>
      {year ? <CalendarVersion key={year.id} year={year} /> : <Empty title="Choose an academic year" />}
    </section>
  </>;
}

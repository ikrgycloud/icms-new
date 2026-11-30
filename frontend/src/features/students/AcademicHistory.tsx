import { useState } from 'react';
import { Alert, Button } from '@mui/material';
import ArrowBack from '@mui/icons-material/ArrowBack';
import FileDownloadOutlined from '@mui/icons-material/FileDownloadOutlined';
import { Link, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useWorkspace } from '../../app/workspace';
import { Empty, PageHeading, Pagination, QueryView, SearchField, SelectField, StatusPill, formatDate } from '../../components/ui';
import { downloadCsv, explain, params } from '../../services/api';
import type { Named, Page } from '../../services/types';
import type { PlacementHistory } from '../progression/model';

type CourseAttempt = {
  offering_id: string; code: string; course_name: string; academic_year: string; semester: string; section: string;
  outcome: string; percentage: string | null; earned_credits: string | null; published_at: string | null;
  registered_at: string; withdrawn_at: string | null;
};
type History = Page<CourseAttempt> & {
  name: string; registration_number: string; enrolled_at: string; first_placement: string | null;
  current_placement: string | null; total_attempts: number; earned_credits: string;
};

const outcomes = [
  { id: 'awaiting_result', name: 'Awaiting result' }, { id: 'passed', name: 'Pass' },
  { id: 'failed', name: 'Fail' }, { id: 'incomplete', name: 'Incomplete' }, { id: 'withdrawn', name: 'Withdrawn' },
];

export function AcademicHistory() {
  const { studentId } = useParams();
  const { session, access } = useWorkspace();
  const canList = useCan('student.read');
  const canExport = useCan('student.history.export');
  const canReadRollovers = useCan('progression.read');
  const canReadGraduation = useCan('graduation.read');
  const canReadSectionChanges = useCan('student.placement.read');
  const path = `/students/${studentId}/academic-history`;
  const [q, setQ] = useState('');
  const [year, setYear] = useState('');
  const [outcome, setOutcome] = useState('');
  const [offset, setOffset] = useState(0);
  const [placementOffset, setPlacementOffset] = useState(0);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState('');
  const filters = { q, year_id: year, outcome };
  const history = useGroupQuery<History>(`${path}${params({ ...filters, offset })}`);
  const report = history.data;
  const years = useGroupQuery<Named[]>(`${path}/years`);
  const placements = useGroupQuery<Page<PlacementHistory>>(`${path}/placements${params({ offset: placementOffset })}`);

  async function exportCurrentView() {
    setError('');
    setExporting(true);
    try {
      const blob = await downloadCsv(`/groups/${session.group_id}${path}/export${params(filters)}`, access?.id);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = 'academic-history.csv';
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (failure) {
      setError(explain(failure));
    } finally {
      setExporting(false);
    }
  }

  return <>
    {canList && <Button component={Link} to="/students" startIcon={<ArrowBack />} className="back-link">Student records</Button>}
    <PageHeading title={report ? `${report.name} · Academic history` : 'Academic history'} description={report?.registration_number}>
      {report && canReadGraduation && <Button component={Link} to={`/students/${studentId}/graduation`}>Graduation</Button>}
    </PageHeading>
    {report &&
      <section className="panel detail-panel" aria-labelledby="enrollment-history-heading">
        <h2 id="enrollment-history-heading">Enrollment</h2>
        <dl className="record-details">
          <dt>Enrolled</dt><dd>{formatDate(report.enrolled_at)}</dd>
          <dt>Initial placement</dt><dd>{report.first_placement ?? 'Unassigned'}</dd>
          <dt>Current placement</dt><dd>{report.current_placement ?? 'Unassigned'}</dd>
        </dl>
      </section>}
    <section className="panel" aria-labelledby="course-history-heading">
      <div className="panel-heading">
        <div><h2 id="course-history-heading">Course history</h2>
          {report && <p>{report.total_attempts} course {report.total_attempts === 1 ? 'record' : 'records'} · {Number(report.earned_credits).toFixed(2)} earned credits</p>}
        </div>
        {canExport && report && <Button variant="outlined" startIcon={<FileDownloadOutlined />} loading={exporting}
          onClick={() => void exportCurrentView()}>Export CSV</Button>}
      </div>
      {error && <Alert severity="error" onClose={() => setError('')}>{error}</Alert>}
      <div className="filters">
        <SearchField label="Search courses" value={q} onChange={(value) => { setQ(value); setOffset(0); }} />
        <SelectField label="Academic year" placeholder="All academic years" options={years.data ?? []} value={year}
          onChange={(event) => { setYear(event.target.value); setOffset(0); }} />
        <SelectField label="Outcome" placeholder="All outcomes" options={outcomes} value={outcome}
          onChange={(event) => { setOutcome(event.target.value); setOffset(0); }} />
      </div>
      <QueryView query={history}>{(data) => <>
        {data.items.length ? <div className="table-wrap"><table>
          <thead><tr><th>Course</th><th>Academic period</th><th>Outcome</th><th>Result</th><th>Credits</th><th>Published</th></tr></thead>
          <tbody>{data.items.map((item) => <tr key={item.offering_id}>
            <td><strong>{item.code}</strong><small className="table-subtitle">{item.course_name}</small></td>
            <td>{item.academic_year} · {item.semester}<small className="table-subtitle">{item.section}</small></td>
            <td><StatusPill status={item.outcome} />
              {item.withdrawn_at && item.outcome !== 'withdrawn' && <small className="table-subtitle">Registration withdrawn {formatDate(item.withdrawn_at)}</small>}
            </td>
            <td>{item.percentage === null ? '—' : `${Number(item.percentage).toFixed(2)}%`}</td>
            <td>{item.earned_credits === null ? '—' : Number(item.earned_credits).toFixed(2)}</td>
            <td>{item.published_at ? formatDate(item.published_at) : '—'}</td>
          </tr>)}</tbody>
        </table></div> : <Empty title="No matching course records" />}
        <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
      </>}</QueryView>
    </section>
    <section className="panel" aria-labelledby="placement-history-heading">
      <div className="panel-heading"><h2 id="placement-history-heading">Placement history</h2></div>
      <QueryView query={placements}>{(data) => <>
        {data.items.length ? <div className="table-wrap"><table>
          <thead><tr><th>Source</th><th>Destination</th><th>Moved</th><th>Reversed</th></tr></thead>
          <tbody>{data.items.map((item) => <tr key={item.rollover_id ?? item.section_change_id}>
            <td>{item.source_name}</td>
            <td>{canReadRollovers && item.rollover_id ? <Link className="table-link" to={`/progression/rollovers/${item.rollover_id}`}>{item.target_name}</Link>
              : canReadSectionChanges && item.section_change_id ? <Link className="table-link" to={`/students/${studentId}/placement`}>{item.target_name}</Link> : item.target_name}</td>
            <td>{formatDate(item.moved_at)}</td><td>{item.reversed_at ? formatDate(item.reversed_at) : '—'}</td>
          </tr>)}</tbody>
        </table></div> : <Empty title="No placement changes recorded" />}
        <Pagination offset={placementOffset} hasMore={data.has_more} onChange={setPlacementOffset} />
      </>}</QueryView>
    </section>
  </>;
}

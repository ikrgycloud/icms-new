import { useState } from 'react';
import { Button } from '@mui/material';
import Add from '@mui/icons-material/Add';
import { Link } from 'react-router-dom';
import { useCan, useGroupQuery } from '../../app/workspace';
import { Empty, Pagination, QueryView, StatusPill, formatDate } from '../../components/ui';
import type { Page } from '../../services/types';
import type { Offering } from '../teaching/model';
import { AssessmentForm } from './AssessmentForm';
import type { Assessment } from './model';

export function AssessmentList({ offering, active }: { offering: Offering; active: boolean }) {
  const canManage = useCan('assessment.manage');
  const canReadDrafts = useCan('assessment.read');
  const [creating, setCreating] = useState(false);
  const [offset, setOffset] = useState(0);
  const assessments = useGroupQuery<Page<Assessment>>(`/assessments/offerings/${offering.id}?offset=${offset}`);
  return <>
    <div className="panel-heading">
      <h2>Assessments · {offering.course.code}</h2>
      {active && canManage && canReadDrafts && <Button startIcon={<Add />} variant="contained" onClick={() => setCreating(true)}>New assessment</Button>}
    </div>
    <QueryView query={assessments}>{(data) => <>
      {data.items.length ? <div className="table-wrap"><table>
        <thead><tr><th>Assessment</th><th>Date</th><th>Maximum points</th><th>Status</th></tr></thead>
        <tbody>{data.items.map((assessment) => <tr key={assessment.id}>
          <td><Link className="table-link" to={`/assessments/${assessment.id}`}>{assessment.title}</Link></td>
          <td>{formatDate(assessment.assessment_date)}</td><td>{assessment.max_points}</td>
          <td><StatusPill status={assessment.status} /></td>
        </tr>)}</tbody>
      </table></div> : <Empty title="No assessments to display" />}
      <Pagination offset={offset} hasMore={data.has_more} onChange={setOffset} />
    </>}</QueryView>
    {creating && <AssessmentForm offeringId={offering.id} close={() => { setCreating(false); setOffset(0); }} />}
  </>;
}

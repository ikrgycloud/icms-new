import { Button } from '@mui/material';
import { Empty, StatusPill } from '../../components/ui';
import type { Candidate, Summary } from './model';

export function Cohort({ rows, summary, selectException, showPlacement = false }: {
  rows: Candidate[]; summary: Summary; selectException?: (candidate: Candidate) => void; showPlacement?: boolean;
}) {
  return <>
    <div className="filters">
      <span>Eligible {summary.eligible}</span><span>Held {summary.held}</span><span>Exceptions {summary.exception}</span>
    </div>
    {rows.length ? <div className="table-wrap"><table>
      <thead><tr><th>Student</th><th>Earned credits</th><th>Outcome</th><th>Reasons and backlogs</th>
        {showPlacement && <th>Placement</th>}{selectException && <th>Actions</th>}
      </tr></thead>
      <tbody>{rows.map((row) => <tr key={row.id}>
        <td>{row.name}<small className="table-subtitle">{row.registration_number}</small></td>
        <td>{row.credits}</td><td><StatusPill status={row.outcome} /></td>
        <td>
          {row.reasons.length ? <ul className="teaching-course-list">{row.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul> : 'Checks passed'}
          {row.backlogs.length > 0 && <small className="table-subtitle">Backlogs · {row.backlogs.join(', ')}</small>}
          {row.exception_reason && <small className="table-subtitle">Exception · {row.exception_reason}</small>}
        </td>
        {showPlacement && <td>{row.placement && <StatusPill status={row.placement} />}</td>}
        {selectException && <td>{row.outcome !== 'eligible' &&
          <Button size="small" onClick={() => selectException(row)}>{row.exception_reason ? 'Edit exception' : 'Propose exception'}</Button>}
        </td>}
      </tr>)}</tbody>
    </table></div> : <Empty title="No students on this page" />}
  </>;
}

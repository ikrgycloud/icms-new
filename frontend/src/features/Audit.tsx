import { useState } from 'react';
import { Alert, Button } from '@mui/material';
import VerifiedUserOutlined from '@mui/icons-material/VerifiedUserOutlined';
import { useMutation } from '@tanstack/react-query';
import { useGroupQuery, useWorkspace } from '../app/workspace';
import { Empty, PageHeading, QueryView, formatDate } from '../components/ui';
import { api, explain, params } from '../services/api';
import type { AuditEntry } from '../services/types';
import { auditLabel } from './auditLabels';

export function AuditPage() {
  const { access, session } = useWorkspace();
  const [cursors, setCursors] = useState<number[]>([]);
  const before = cursors.at(-1);
  const events = useGroupQuery<{ items: AuditEntry[]; next_before: number | null }>(`/audit${params({ before })}`);
  const verification = useMutation({
    mutationFn: () => api<{ valid: boolean; checked: number }>(`/groups/${session.group_id}/audit/verify`, {
      method: 'POST', grant: access?.id,
    }),
  });
  return <>
    <PageHeading title="Audit history" description="Review organization changes and verify the integrity of the ledger.">
      <Button variant="outlined" startIcon={<VerifiedUserOutlined />} loading={verification.isPending}
        onClick={() => verification.mutate()}>Verify ledger</Button>
    </PageHeading>
    {verification.isError && <Alert severity="error">{explain(verification.error)}</Alert>}
    {verification.data && <Alert severity={verification.data.valid ? 'success' : 'error'}>
      {verification.data.valid ? `Ledger verified. ${verification.data.checked} entries checked.` :
        `The ledger could not be verified after ${verification.data.checked} entries.`}
    </Alert>}
    <section className="panel">
      <QueryView query={events}>{(data) => data.items.length ? <>
        <div className="table-wrap"><table><thead><tr><th>Event</th><th>Role</th><th>Date</th><th>Record</th></tr></thead>
          <tbody>{data.items.map((event) => <tr key={event.sequence}>
            <td><strong>{auditLabel(event)}</strong><small className="table-subtitle">Entry {event.sequence}</small></td>
            <td>{event.role}</td><td>{formatDate(event.occurred_at)}</td>
            <td><details className="audit-details"><summary>Details</summary>
              <dl><dt>Entity</dt><dd>{event.entity_id}</dd><dt>Request</dt><dd>{event.request_id}</dd>
                <dt>Digest</dt><dd>{event.digest}</dd></dl>
              {Object.keys(event.data).length > 0 && <pre>{JSON.stringify(event.data, null, 2)}</pre>}
            </details></td>
          </tr>)}</tbody></table></div>
        {(cursors.length > 0 || data.next_before !== null) && <div className="pagination">
          <Button size="small" disabled={!cursors.length} onClick={() => setCursors(cursors.slice(0, -1))}>Newer</Button>
          <Button size="small" disabled={data.next_before === null}
            onClick={() => setCursors([...cursors, data.next_before!])}>Older</Button>
        </div>}
      </> : <Empty title="No entries in this audit ledger" />}</QueryView>
    </section>
  </>;
}

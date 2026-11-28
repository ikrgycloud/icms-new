import { useState } from 'react';
import { Button } from '@mui/material';
import Add from '@mui/icons-material/Add';
import BusinessOutlined from '@mui/icons-material/BusinessOutlined';
import CheckCircleOutline from '@mui/icons-material/CheckCircleOutline';
import PauseCircleOutline from '@mui/icons-material/PauseCircleOutline';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { useWorkspace } from '../app/workspace';
import {
  Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SearchField, SelectField, StatusPill, formText,
} from '../components/ui';
import { api, params } from '../services/api';
import type { RegistryItem, RegistryPage } from '../services/types';

type PlatformSummary = { total: number; active: number; suspended: number };

export function AccountFields() {
  const { config } = useWorkspace();
  return <>
    <Field name="username" label="Username" required slotProps={{ htmlInput: { minLength: 3, maxLength: 120 } }} />
    {config.mode === 'local' ? <Field name="password" type="password" label="Temporary password" required
      helperText="Use 15 to 128 characters." autoComplete="new-password" slotProps={{ htmlInput: { minLength: 15, maxLength: 128 } }} /> :
      <Field name="oidc_subject" label="Identity provider subject" required slotProps={{ htmlInput: { maxLength: 255 } }} />}
  </>;
}
export function accountPayload(form: FormData) {
  return {
    username: formText(form, 'username'),
    ...(form.has('password') ? { password: String(form.get('password')) } : { oidc_subject: formText(form, 'oidc_subject') }),
  };
}

export function Platform() {
  const [search, setSearch] = useSearchParams();
  const q = search.get('q') ?? '';
  const [status, setStatus] = useState('');
  const [offset, setOffset] = useState(0);
  const [dialog, setDialog] = useState<{ type: 'new' } | { type: 'edit' | 'owner'; group: RegistryItem }>();
  const client = useQueryClient();
  const overview = useQuery({
    queryKey: ['platform', 'overview'], queryFn: ({ signal }) => api<PlatformSummary>('/platform/overview', { signal }),
  });
  const groups = useQuery({
    queryKey: ['platform', 'groups', q, status, offset],
    queryFn: ({ signal }) => api<RegistryPage>(`/groups${params({ q, status, offset })}`, { signal }),
  });
  async function save(form: FormData) {
    if (!dialog) return;
    if (dialog.type === 'owner') {
      await api(`/platform/groups/${dialog.group.id}/administrators`, { method: 'POST', body: accountPayload(form) });
    } else if (dialog.type === 'edit') {
      await api(`/platform/groups/${dialog.group.id}`, {
        method: 'PATCH',
        body: { name: formText(form, 'name'), version: dialog.group.version, active: formText(form, 'status') === 'active' },
      });
    } else {
      await api('/platform/groups', { method: 'POST', body: { name: formText(form, 'name') } });
    }
    await client.invalidateQueries({ queryKey: ['platform'] });
  }
  return <>
    <PageHeading title="Platform administration" description="Provision educational groups and manage their availability.">
      <Button variant="contained" startIcon={<Add />} onClick={() => setDialog({ type: 'new' })}>Provision group</Button>
    </PageHeading>
    <QueryView query={overview}>{(summary) => <div className="metric-grid platform-metrics">
      {([
        ['total', 'Educational groups', BusinessOutlined, 'mint'],
        ['active', 'Active groups', CheckCircleOutline, 'blue'],
        ['suspended', 'Suspended groups', PauseCircleOutline, 'amber'],
      ] as const).map(([key, label, Icon, color]) => <div key={key} className="panel metric-card">
        <span className={`metric-icon ${color}`}><Icon fontSize="small" /></span>
        <span className="metric-label">{label}</span><strong>{summary[key].toLocaleString('en-IN')}</strong>
      </div>)}
    </div>}</QueryView>
    <section className="panel">
      <div className="panel-heading"><div><h2>Educational groups</h2></div></div>
      <div className="filters">
        <SearchField value={q} label="Search educational groups" onChange={(value) => { setSearch({ q: value }, { replace: true }); setOffset(0); }} />
        <SelectField label="Status" placeholder="All statuses" value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}
          options={[{ id: 'active', name: 'Active' }, { id: 'suspended', name: 'Suspended' }]} />
      </div>
      <QueryView query={groups}>{({ items, total }) => items.length ? <>
        <div className="table-wrap"><table><thead><tr><th>Group</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody>{items.map((group) => <tr key={group.id}>
            <td><strong>{group.name}</strong></td><td><StatusPill status={group.active ? 'active' : 'suspended'} /></td>
            <td><div className="row-actions">
              <Button size="small" onClick={() => setDialog({ type: 'edit', group })}>Edit group</Button>
              {group.active && <Button size="small" onClick={() => setDialog({ type: 'owner', group })}>Add administrator</Button>}
            </div></td>
          </tr>)}</tbody></table></div>
        <Pagination offset={offset} hasMore={offset + 25 < total} onChange={setOffset} />
      </> : <><Empty title="No educational groups found" /><Pagination offset={offset} hasMore={false} onChange={setOffset} /></>}</QueryView>
    </section>
    {dialog && <FormDialog title={dialog.type === 'new' ? 'Provision an educational group' :
      dialog.type === 'owner' ? `Add administrator · ${dialog.group.name}` : 'Edit educational group'}
    close={() => setDialog(undefined)} submit={save} submitLabel={dialog.type === 'owner' ? 'Create account' : 'Save group'}>
      {dialog.type === 'owner' ? <AccountFields /> : <>
        <Field name="name" label="Group name" defaultValue={dialog.type === 'edit' ? dialog.group.name : ''} required
          slotProps={{ htmlInput: { maxLength: 200 } }} />
        {dialog.type === 'edit' && <SelectField label="Status" name="status" defaultValue={dialog.group.active ? 'active' : 'suspended'}
          options={[{ id: 'active', name: 'Active' }, { id: 'suspended', name: 'Suspended' }]} required />}
      </>}
    </FormDialog>}
  </>;
}

import { useState } from 'react';
import { Alert, Button, Checkbox, FormControlLabel } from '@mui/material';
import Add from '@mui/icons-material/Add';
import { useGroupQuery, useGroupWrite, useWorkspace } from '../app/workspace';
import {
  Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SearchField, SelectField, StatusPill, formatDate, formText,
} from '../components/ui';
import { params } from '../services/api';
import type { AccessRegistry, Account, Grant, RegistryPage, Scope } from '../services/types';
import { accountPayload, AccountFields } from './Platform';

type Tab = 'Accounts' | 'Roles' | 'Assignments';
type Editor = 'account' | 'role' | 'assignment' | { user: Account } | { grant: Grant };

const scopeOptions = [
  { id: 'group', name: 'Group' }, { id: 'institution', name: 'Institution' },
  { id: 'campus', name: 'Campus' }, { id: 'department', name: 'Department' },
];

function AccessForm({ editor, data, close }: { editor: Editor; data: AccessRegistry; close: () => void }) {
  const { access, session } = useWorkspace();
  const [scope, setScope] = useState<Scope>('group');
  const [scopeSearch, setScopeSearch] = useState('');
  const write = useGroupWrite();
  const choices = useGroupQuery<RegistryPage>(`/access/scopes/${scope}${params({ q: scopeSearch })}`,
    editor === 'assignment' && scope !== 'group');
  if (editor === 'account') return <FormDialog title="Create a group account" close={close} submitLabel="Create account"
    submit={(values) => write('/access/users', 'POST', accountPayload(values))}>
    <AccountFields />
  </FormDialog>;
  if (editor === 'role') return <FormDialog title="Create a role" close={close} submitLabel="Create role"
    submit={(values) => write('/access/roles', 'POST', {
      name: formText(values, 'name'), permissions: values.getAll('permission'),
    })}>
    <Field label="Role name" name="name" required slotProps={{ htmlInput: { maxLength: 120 } }} />
    <fieldset className="permission-list"><legend>Permissions</legend>
      {Object.entries(data.permissions).filter(([permission]) => access?.permissions.includes(permission))
        .map(([permission, label]) => <FormControlLabel key={permission} label={label}
          control={<Checkbox size="small" name="permission" value={permission} />} />)}
    </fieldset>
  </FormDialog>;
  if (editor === 'assignment') return <FormDialog title="Assign a role" close={close} submitLabel="Assign role"
    submit={(values) => write('/access/grants', 'POST', {
      user_id: formText(values, 'account'), role_id: formText(values, 'role'), scope_kind: scope,
      scope_id: scope === 'group' ? session.group_id : formText(values, 'scope_id'),
      starts_at: formText(values, 'starts_at') ? new Date(formText(values, 'starts_at')).toISOString() : null,
      ends_at: formText(values, 'ends_at') ? new Date(formText(values, 'ends_at')).toISOString() : null,
    })}>
    <SelectField label="Account" name="account" required
      options={data.users.filter((user) => !user.owner && user.active && user.id !== session.user_id)
        .map((user) => ({ id: user.id, name: user.username }))} />
    <SelectField label="Role" name="role" required options={data.roles.filter((role) =>
      role.permissions.every((permission) => access?.permissions.includes(permission)))} />
    <SelectField label="Scope type" value={scope} onChange={(event) => {
      setScope(event.target.value as Scope); setScopeSearch('');
    }} options={scopeOptions} required />
    {scope !== 'group' && <>
      <SearchField label="Find the scope by name" value={scopeSearch} onChange={setScopeSearch} />
      <SelectField key={scope} label="Organization scope" name="scope_id" options={choices.data?.items ?? []} required
        helperText={choices.isError ? 'The scope list could not be loaded.' : undefined} />
    </>}
    <Field type="datetime-local" label="Starts at (local time)" name="starts_at" slotProps={{ inputLabel: { shrink: true } }}
      helperText="Leave blank to start immediately." />
    <Field type="datetime-local" label="Ends at (local time)" name="ends_at" slotProps={{ inputLabel: { shrink: true } }}
      helperText="Leave blank for an open-ended assignment." />
  </FormDialog>;
  if ('user' in editor) return <FormDialog title={editor.user.active ? 'Suspend account' : 'Reactivate account'}
    close={close} submitLabel={editor.user.active ? 'Suspend' : 'Reactivate'}
    submit={() => write(`/access/users/${editor.user.id}`, 'PATCH', { active: !editor.user.active })}>
    <p>{editor.user.active ? `Suspend ${editor.user.username} and revoke their local sessions?` :
      `Restore sign-in for ${editor.user.username}?`}</p>
  </FormDialog>;
  return <FormDialog title="Revoke assignment" submitLabel="Revoke role" close={close}
    submit={() => write(`/access/grants/${editor.grant.id}`, 'DELETE')}>
    <p>Revoke this role assignment immediately?</p>
  </FormDialog>;
}

export function AccessPage() {
  const { access } = useWorkspace();
  const [tab, setTab] = useState<Tab>('Accounts');
  const [q, setQ] = useState('');
  const [offset, setOffset] = useState(0);
  const [editor, setEditor] = useState<Editor>();
  const registry = useGroupQuery<AccessRegistry>(`/access${params({ offset, q })}`);
  return <>
    <PageHeading title="Users & roles" description="Create accounts and grant access at an organizational scope." />
    <QueryView query={registry}>{(data) => <>
      <section className="panel">
        <div className="tabs" aria-label="Access registry">
          {(['Accounts', 'Roles', 'Assignments'] as const).map((label) =>
            <Button key={label} aria-pressed={tab === label} onClick={() => setTab(label)}>{label}</Button>)}
        </div>
        <div className="filters">
          {tab !== 'Roles' && <SearchField label="Search accounts" value={q} onChange={(value) => { setQ(value); setOffset(0); }} />}
          <Button variant="contained" startIcon={<Add />} onClick={() =>
            setEditor({ Accounts: 'account', Roles: 'role', Assignments: 'assignment' }[tab] as Editor)}>
            {{ Accounts: 'Create account', Roles: 'Create role', Assignments: 'Assign role' }[tab]}
          </Button>
        </div>
        {tab === 'Accounts' && (data.users.length > 0 ? <div className="table-wrap"><table>
          <thead><tr><th>Account</th><th>Account type</th><th>Status</th>{access?.id === 'owner' && <th>Actions</th>}</tr></thead>
          <tbody>{data.users.map((user) => <tr key={user.id}><td><strong>{user.username}</strong></td>
            <td>{user.owner ? 'Group administrator' : 'Member'}</td>
            <td><StatusPill status={user.active ? 'active' : 'suspended'} /></td>
            {access?.id === 'owner' && <td>{!user.owner && <Button size="small" onClick={() => setEditor({ user })}>
              {user.active ? 'Suspend' : 'Reactivate'}
            </Button>}</td>}
          </tr>)}</tbody></table></div> : <Empty title="No matching accounts" />)}
        {tab === 'Roles' && (data.roles.length > 0 ? <div className="table-wrap"><table>
          <thead><tr><th>Role</th><th>Permissions</th></tr></thead>
          <tbody>{data.roles.map((role) => <tr key={role.id}><td><strong>{role.name}</strong></td>
            <td>{role.permissions.map((permission) => data.permissions[permission]).join(', ')}</td></tr>)}</tbody>
        </table></div> : <Empty title="No custom roles yet" />)}
        {tab === 'Assignments' && (data.grants.length > 0 ? <div className="table-wrap"><table>
          <thead><tr><th>Account</th><th>Role</th><th>Scope</th><th>Validity</th><th>Actions</th></tr></thead>
          <tbody>{data.grants.map((grant) => {
            const role = data.roles.find((role) => role.id === grant.role_id);
            return <tr key={grant.id}><td><strong>{data.users.find((user) => user.id === grant.user_id)?.username}</strong></td>
              <td>{role?.name}</td><td className="capitalize">{grant.scope_kind}<small className="table-subtitle">{grant.scope_id}</small></td>
              <td>{formatDate(grant.starts_at)}{grant.ends_at ? ` – ${formatDate(grant.ends_at)}` : ''}
                {grant.revoked_at && <small className="table-subtitle">Revoked {formatDate(grant.revoked_at)}</small>}</td>
              <td>{!grant.revoked_at && role?.permissions.every((permission) => access?.permissions.includes(permission)) &&
                <Button size="small" onClick={() => setEditor({ grant })}>Revoke</Button>}</td>
            </tr>;
          })}</tbody></table></div> : <Empty title="No assignments for these accounts" />)}
        {tab !== 'Roles' && <Pagination offset={offset} size={50} hasMore={data.has_more_users} onChange={setOffset} />}
      </section>
      {editor && <AccessForm editor={editor} data={data} close={() => setEditor(undefined)} />}
    </>}</QueryView>
    {tab === 'Assignments' && q && <Alert severity="info">Assignments are filtered by the account search.</Alert>}
  </>;
}

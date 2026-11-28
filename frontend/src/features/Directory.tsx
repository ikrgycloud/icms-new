import { useState } from 'react';
import { Button, IconButton, Tooltip } from '@mui/material';
import Add from '@mui/icons-material/Add';
import EditOutlined from '@mui/icons-material/EditOutlined';
import { useSearchParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite, useWorkspace } from '../app/workspace';
import {
  Empty, Field, FormDialog, PageHeading, Pagination, QueryView, SearchField, SelectField, StatusPill, formText,
} from '../components/ui';
import { params } from '../services/api';
import type { Kind, RegistryItem, RegistryPage } from '../services/types';
import { DIRECTORY_TYPES, visibleDirectory } from './directoryTypes';

type ChildKind = Exclude<Kind, 'group'>;

function EditRegistry({ kind, row, close }: { kind: ChildKind; row: RegistryItem | null; close: () => void }) {
  const { access } = useWorkspace();
  const write = useGroupWrite();
  const spec = DIRECTORY_TYPES[kind];
  const [parent, setParent] = useState(row?.parent_id ?? '');
  const choices = useGroupQuery<RegistryPage>(`/directory/${spec.parent}?limit=100&status=active`,
    !row && spec.parent !== 'group');
  const schools = useGroupQuery<RegistryPage>(`/directory/school${params({ campus: parent, limit: 100, status: 'active' })}`,
    kind === 'department' && !!parent);
  const editingOwnScope = row?.id === access?.scope_id && kind === access?.scope_kind;
  return <FormDialog title={`${row ? 'Edit' : 'Add'} ${spec.singular.toLowerCase()}`} close={close}
    submitLabel={row ? 'Save changes' : 'Add record'} submit={(values) => {
      const body: Record<string, unknown> = { name: formText(values, 'name') };
      if (kind === 'institution') body.category = formText(values, 'category') || null;
      if (kind === 'institution' || kind === 'campus') body.city = formText(values, 'city') || null;
      if (kind === 'department' && (schools.data || !row?.school_id)) body.school_id = formText(values, 'school') || null;
      if (row) {
        body.version = row.version;
        if (!editingOwnScope) body.active = formText(values, 'status') === 'active';
      } else if (spec.parent !== 'group') body.parent_id = parent;
      return write(`/directory/${kind}${row ? `/${row.id}` : ''}`, row ? 'PATCH' : 'POST', body);
    }}>
    <Field name="name" label={`${spec.singular} name`} defaultValue={row?.name ?? ''} required
      slotProps={{ htmlInput: { maxLength: 200 } }} />
    {!row && spec.parent !== 'group' && <SelectField
      label={DIRECTORY_TYPES[spec.parent].singular} value={parent} onChange={(event) => setParent(event.target.value)}
      options={choices.data?.items ?? []} required helperText={choices.isError ? 'Parent organizations could not be loaded.' : undefined}
    />}
    {kind === 'institution' && <Field name="category" label="Institution type" defaultValue={row?.category ?? ''}
      slotProps={{ htmlInput: { maxLength: 60 } }} />}
    {(kind === 'institution' || kind === 'campus') && <Field name="city" label="City" defaultValue={row?.city ?? ''}
      slotProps={{ htmlInput: { maxLength: 120 } }} />}
    {kind === 'department' && parent && schools.data && <SelectField
      key={parent} name="school" label="School or faculty" defaultValue={row?.school_id ?? ''}
      options={schools.data.items} placeholder="No school or faculty"
    />}
    {row && !editingOwnScope && <SelectField name="status" label="Status" defaultValue={row.active ? 'active' : 'suspended'}
      options={[{ id: 'active', name: 'Active' }, { id: 'suspended', name: 'Suspended' }]} required />}
  </FormDialog>;
}

function DirectoryRegistry({ kind, initialSearch, chooseKind }: {
  kind: ChildKind; initialSearch: string; chooseKind: (kind: ChildKind) => void;
}) {
  const { access } = useWorkspace();
  const canWrite = useCan('directory.write');
  const [q, setQ] = useState(initialSearch);
  const [status, setStatus] = useState('');
  const [institution, setInstitution] = useState('');
  const [campus, setCampus] = useState('');
  const [descending, setDescending] = useState(false);
  const [offset, setOffset] = useState(0);
  const [edit, setEdit] = useState<RegistryItem | null | undefined>();
  const spec = DIRECTORY_TYPES[kind];
  const canCreate = canWrite && (spec.parent === 'group' ? access?.scope_kind === 'group' :
    DIRECTORY_TYPES[spec.parent].scopes.includes(access!.scope_kind));
  const canFilterInstitutions = kind !== 'institution' && ['group', 'institution'].includes(access!.scope_kind);
  const canFilterCampuses = ['school', 'department', 'program'].includes(kind) && access!.scope_kind !== 'department';
  const institutions = useGroupQuery<RegistryPage>('/directory/institution?limit=100', canFilterInstitutions);
  const campuses = useGroupQuery<RegistryPage>(
    `/directory/campus${params({ institution, limit: 100 })}`, canFilterCampuses);
  const registry = useGroupQuery<RegistryPage>(
    `/directory/${kind}${params({ q, status, institution, campus, offset, descending, limit: 25 })}`);

  return <>
    <PageHeading title="Organization directory" description="Manage the academic and campus structure in your scope.">
      {canCreate && <Button variant="contained" startIcon={<Add />} onClick={() => setEdit(null)}>Add {spec.singular.toLowerCase()}</Button>}
    </PageHeading>
    <section className="panel">
      <div className="tabs" aria-label="Organization types">
        {visibleDirectory(access?.scope_kind).map((type) => <Button
          key={type} aria-pressed={type === kind} onClick={() => chooseKind(type)}
        >{DIRECTORY_TYPES[type].title}</Button>)}
      </div>
      <div className="filters">
        <SearchField value={q} label={`Search ${spec.title.toLowerCase()}`} onChange={(value) => { setQ(value); setOffset(0); }} />
        <SelectField label="Status" placeholder="All statuses" value={status}
          onChange={(event) => { setStatus(event.target.value); setOffset(0); }}
          options={[{ id: 'active', name: 'Active' }, { id: 'suspended', name: 'Suspended' }]} />
        {canFilterInstitutions && <SelectField label="Institution" placeholder="All institutions" value={institution}
          options={institutions.data?.items ?? []} onChange={(event) => {
            setInstitution(event.target.value); setCampus(''); setOffset(0);
          }} />}
        {canFilterCampuses && <SelectField label="Campus" placeholder="All campuses" value={campus}
          options={campuses.data?.items ?? []} onChange={(event) => { setCampus(event.target.value); setOffset(0); }} />}
      </div>
      <QueryView query={registry}>{(data) => <>
        {!data.items.length ? <Empty title={`No ${spec.title.toLowerCase()} found`} message="Change the filters or add an organization in your scope." /> :
          <div className="table-wrap"><table>
            <thead><tr><th aria-sort={descending ? 'descending' : 'ascending'}>
              <Button color="inherit" onClick={() => { setDescending(!descending); setOffset(0); }}>
                Name {descending ? '↓' : '↑'}
              </Button>
            </th><th>{kind === 'institution' ? 'Location' : 'Parent organization'}</th><th>Status</th>{canWrite && <th>Actions</th>}</tr></thead>
            <tbody>{data.items.map((row) => <tr key={row.id}>
              <td><strong>{row.name}</strong>{row.category && <small className="table-subtitle">{row.category}</small>}</td>
              <td>{(kind === 'institution' ? row.city : row.parent_name) || '—'}</td>
              <td><StatusPill status={row.active ? 'active' : 'suspended'} /></td>
              {canWrite && <td><Tooltip title={`Edit ${row.name}`}><IconButton aria-label={`Edit ${row.name}`} onClick={() => setEdit(row)}>
                <EditOutlined fontSize="small" />
              </IconButton></Tooltip></td>}
            </tr>)}</tbody>
          </table></div>}
        <Pagination offset={offset} hasMore={offset + 25 < data.total} onChange={setOffset} />
      </>}</QueryView>
    </section>
    {edit !== undefined && <EditRegistry kind={kind} row={edit} close={() => setEdit(undefined)} />}
  </>;
}

export function Directory() {
  const { access } = useWorkspace();
  const [search, setSearch] = useSearchParams();
  const types = visibleDirectory(access?.scope_kind);
  const requested = search.get('kind') as ChildKind;
  const kind = types.includes(requested) ? requested : types[0];
  const q = search.get('q') ?? '';
  return <DirectoryRegistry key={`${kind}:${q}`} kind={kind} initialSearch={q}
    chooseKind={(type) => setSearch({ kind: type })} />;
}

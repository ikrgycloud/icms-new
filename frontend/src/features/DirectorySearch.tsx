import { useState } from 'react';
import { Button, Dialog, DialogContent, DialogTitle } from '@mui/material';
import EastOutlined from '@mui/icons-material/EastOutlined';
import { useQueries } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { useWorkspace } from '../app/workspace';
import { api, params } from '../services/api';
import type { Kind, RegistryPage } from '../services/types';
import { Empty, SearchField } from '../components/ui';
import { DIRECTORY_TYPES, visibleDirectory } from './directoryTypes';

export function DirectorySearch({ close }: { close: () => void }) {
  const [value, setValue] = useState('');
  const { session, access } = useWorkspace();
  const navigate = useNavigate();
  const q = value.trim();
  const kinds: Kind[] = session.platform ? ['group'] : visibleDirectory(access?.scope_kind);
  const results = useQueries({ queries: kinds.map((kind) => ({
    queryKey: ['directory-search', session.group_id, access?.id, kind, q],
    queryFn: ({ signal }: { signal: AbortSignal }) => api<RegistryPage>(
      (kind === 'group' ? '/groups' : `/groups/${session.group_id}/directory/${kind}`) + params({ q, limit: 4 }),
      { grant: access?.id, signal }),
    enabled: q.length >= 2,
  })) });
  const items = results.flatMap((result, index) =>
    (result.data?.items ?? []).map((item) => ({ ...item, kind: kinds[index] })));
  return <Dialog open fullWidth maxWidth="sm" onClose={close} aria-labelledby="search-title">
    <DialogTitle id="search-title">Search the directory</DialogTitle>
    <DialogContent className="form-fields">
      <SearchField label="Search by organization name" value={value} onChange={setValue} />
      {q.length < 2 ? <p className="muted">Enter at least two characters.</p> :
        results.some((result) => result.isFetching) ? <p role="status">Searching…</p> :
        results.some((result) => result.isError) ? <p role="alert">The directory search could not load.</p> :
        !items.length ? <Empty title="No matching organizations" /> :
        <div className="search-results">{items.map((item) => <Button key={item.id} color="inherit"
          endIcon={<EastOutlined />} onClick={() => {
            navigate((session.platform ? '/' : '/directory') + params({ kind: item.kind, q: item.name }));
            close();
          }}><span>{item.name}<small>{item.kind === 'group' ? 'Educational group' : DIRECTORY_TYPES[item.kind].singular}</small></span></Button>)}
        </div>}
    </DialogContent>
  </Dialog>;
}

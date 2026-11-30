import { useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import {
  Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle, Skeleton, TextField,
} from '@mui/material';
import type { TextFieldProps } from '@mui/material';
import BusinessOutlined from '@mui/icons-material/BusinessOutlined';
import SearchOutlined from '@mui/icons-material/SearchOutlined';
import type { UseQueryResult } from '@tanstack/react-query';
import { explain } from '../services/api';
import type { Named } from '../services/types';

export function PageHeading({ title, description, children }: {
  title: string; description?: string; children?: ReactNode;
}) {
  return <header className="page-heading">
    <div><h1>{title}</h1>{description && <p>{description}</p>}</div>
    {children && <div className="heading-actions">{children}</div>}
  </header>;
}

export function Empty({ title = 'No records found', message, icon }: { title?: string; message?: string; icon?: ReactNode }) {
  return <div className="empty">{icon ?? <BusinessOutlined />}
    <strong>{title}</strong>{message && <p>{message}</p>}
  </div>;
}

export function QueryView<T>({ query, children }: { query: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  if (query.isPending) return <div className="panel loading" aria-busy="true" aria-label="Loading records">
    <Skeleton height={36} width="38%" /><Skeleton height={52} /><Skeleton height={52} /><Skeleton height={52} />
  </div>;
  if (query.isError) return <Alert severity="error" action={<Button color="inherit" onClick={() => void query.refetch()}>Retry</Button>}>
    {explain(query.error)}
  </Alert>;
  return children(query.data);
}

const STATUS: Record<string, [string, string]> = {
  active: ['Active', 'positive'],
  suspended: ['Suspended', 'negative'],
  approved: ['Approved', 'positive'],
  rejected: ['Rejected', 'negative'],
  pending: ['Pending', 'warning'],
  in_review: ['In review', 'warning'],
  returned: ['Returned', 'warning'],
  accepted: ['Accepted', 'positive'],
  enrolled: ['Enrolled', 'positive'],
  offered: ['Offered', 'informative'],
  scheduled: ['Scheduled', 'informative'],
  allocated: ['Allocated', 'positive'],
  draft: ['Draft', 'neutral'],
  finalized: ['Finalized', 'positive'],
  cancelled: ['Cancelled', 'neutral'],
  eligible: ['Eligible', 'positive'],
  shortage: ['Shortage', 'negative'],
  no_sessions: ['No counted sessions', 'neutral'],
  unconfigured: ['Unconfigured', 'neutral'],
  withdrawn: ['Withdrawn', 'neutral'],
  published: ['Published', 'positive'],
  scored: ['Scored', 'informative'],
  absent: ['Absent', 'warning'],
  unmarked: ['Unmarked', 'neutral'],
  passed: ['Pass', 'positive'],
  failed: ['Fail', 'negative'],
  incomplete: ['Incomplete', 'warning'],
  awaiting_result: ['Awaiting result', 'neutral'],
  held: ['Held', 'warning'],
  exception: ['Exception', 'informative'],
  applied: ['Applied', 'positive'],
  reversed: ['Reversed', 'neutral'],
  at_destination: ['At destination', 'positive'],
  moved_on: ['Moved on', 'neutral'],
  detained: ['Detained', 'warning'],
  absconded: ['Absconded', 'warning'],
  discontinued: ['Discontinued', 'negative'],
  expired: ['Expired', 'negative'],
  graduated: ['Graduated', 'positive'],
  awarded: ['Awarded', 'positive'],
  archived: ['Archived', 'neutral'],
  valid: ['Valid', 'positive'],
  revoked: ['Revoked', 'negative'],
  on_hold: ['On hold', 'warning'],
  closed: ['Closed', 'neutral'],
};
export function StatusPill({ status }: { status: string }) {
  const [label, tone] = STATUS[status] ?? [status.replaceAll('_', ' '), 'neutral'];
  return <span className={`status-pill ${tone}`}>{label}</span>;
}

export function formatDate(value: string, short = false) {
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric', month: 'short', ...(value.length === 10 ? { timeZone: 'UTC' } : {}), ...(short ? {} : { year: 'numeric' }),
  }).format(new Date(value));
}

export function Field(props: TextFieldProps) {
  return <TextField fullWidth size="small" {...props} />;
}

export function SelectField({ options, placeholder = 'Select an option', ...props }: Omit<TextFieldProps, 'select'> & {
  options: Named[]; placeholder?: string;
}) {
  return <Field select defaultValue={props.value === undefined ? '' : undefined} slotProps={{ select: { native: true, displayEmpty: true }, inputLabel: { shrink: true } }} {...props}>
    <option value="">{placeholder}</option>
    {options.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}
  </Field>;
}

export function SearchField({ value, onChange, label = 'Search records' }: {
  value: string; onChange: (value: string) => void; label?: string;
}) {
  return <TextField
    value={value} onChange={(event) => onChange(event.target.value)} placeholder={label} size="small"
    slotProps={{ htmlInput: { 'aria-label': label, maxLength: 160 }, input: {
      startAdornment: <SearchOutlined className="search-icon" fontSize="small" />,
    } }}
  />;
}

export function Pagination({ offset, hasMore, size = 25, onChange }: {
  offset: number; hasMore: boolean; size?: number; onChange: (offset: number) => void;
}) {
  if (!offset && !hasMore) return null;
  return <div className="pagination">
    <span>Page {Math.floor(offset / size) + 1}</span>
    <Button size="small" disabled={!offset} onClick={() => onChange(Math.max(0, offset - size))}>Previous</Button>
    <Button size="small" disabled={!hasMore} onClick={() => onChange(offset + size)}>Next</Button>
  </div>;
}

export function FormDialog({ title, submitLabel = 'Save changes', close, submit, children }: {
  title: string; submitLabel?: string; close: () => void; submit: (values: FormData) => Promise<unknown>;
  children: ReactNode;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      await submit(new FormData(event.currentTarget));
      close();
    } catch (error) {
      setError(explain(error));
      setBusy(false);
    }
  }
  return <Dialog open fullWidth maxWidth="sm" onClose={busy ? undefined : close} aria-labelledby="form-title">
    <form onSubmit={(event) => void onSubmit(event)}>
      <DialogTitle id="form-title">{title}</DialogTitle>
      <DialogContent className="form-fields">
        {error && <Alert severity="error">{error}</Alert>}
        {children}
      </DialogContent>
      <DialogActions>
        <Button onClick={close} disabled={busy}>Cancel</Button>
        <Button type="submit" variant="contained" loading={busy}>{submitLabel}</Button>
      </DialogActions>
    </form>
  </Dialog>;
}

export function formText(form: FormData, key: string) {
  return String(form.get(key) ?? '').trim();
}

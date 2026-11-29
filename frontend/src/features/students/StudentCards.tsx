import { useState } from 'react';
import type { FormEvent } from 'react';
import { Alert, Button } from '@mui/material';
import ArrowBack from '@mui/icons-material/ArrowBack';
import PrintOutlined from '@mui/icons-material/PrintOutlined';
import { Link, useParams } from 'react-router-dom';
import { useCan, useGroupQuery, useGroupWrite } from '../../app/workspace';
import { Empty, Field, FormDialog, PageHeading, Pagination, QueryView, StatusPill, formText, formatDate } from '../../components/ui';
import { explain, params } from '../../services/api';
import type { Page } from '../../services/types';

type Card = {
  number: string; student_name: string; registration_number: string; institution_name: string;
  issued_on: string; valid_until: string; status: 'valid' | 'expired' | 'revoked' | 'on_hold';
};
type IssuedCard = Card & { revocation_reason: string | null; revoked_at: string | null };
type CardHistory = Page<IssuedCard> & {
  name: string; registration_number: string; current_card: IssuedCard | null; eligible_to_issue: boolean;
};
type Dialog = { kind: 'issue' } | { kind: 'revoke'; number: string };

const printedNumber = (number: string) => number.match(/.{4}/g)?.join('-') ?? number;

function IdentityCard({ card }: { card: Card }) {
  return <article className="student-id-card" aria-label="Student ID card">
    <header><strong>{card.institution_name}</strong><span>Student ID</span></header>
    <div><h2>{card.student_name}</h2><p>{card.registration_number}</p></div>
    <dl className="record-details">
      <dt>Valid through</dt><dd>{formatDate(card.valid_until)}</dd>
      <dt>Card number</dt><dd data-testid="student-card-number">{printedNumber(card.number)}</dd>
    </dl>
  </article>;
}

export function StudentCards() {
  const { studentId } = useParams();
  const path = `/students/${studentId}/id-cards`;
  const canIssue = useCan('student.card.issue');
  const canList = useCan('student.read');
  const write = useGroupWrite();
  const [offset, setOffset] = useState(0);
  const [dialog, setDialog] = useState<Dialog>();
  const record = useGroupQuery<CardHistory>(`${path}?offset=${offset}`);
  const close = () => setDialog(undefined);

  return <QueryView query={record}>{(student) => <>
    {canList && <Button component={Link} to="/students" startIcon={<ArrowBack />} className="back-link">Student records</Button>}
    <PageHeading title={`${student.name} · ID cards`} description={student.registration_number}>
      {student.current_card?.status === 'valid' && <Button startIcon={<PrintOutlined />} onClick={() => window.print()}>Print ID card</Button>}
      {canIssue && student.eligible_to_issue && (!student.current_card || student.current_card.status === 'expired') &&
        <Button variant="contained" onClick={() => setDialog({ kind: 'issue' })}>Issue ID card</Button>}
    </PageHeading>
    {student.current_card?.status === 'valid' && <IdentityCard card={student.current_card} />}
    <section className="panel" aria-labelledby="student-cards-heading">
      <div className="panel-heading"><h2 id="student-cards-heading">Card history</h2></div>
      {student.items.length ? <div className="table-wrap"><table>
        <thead><tr><th>Card number</th><th>Issued</th><th>Valid through</th><th>Status</th><th>Revoked</th>
          {canIssue && <th>Actions</th>}</tr></thead>
        <tbody>{student.items.map((card) => <tr key={card.number}>
          <td>{printedNumber(card.number)}</td><td>{formatDate(card.issued_on)}</td><td>{formatDate(card.valid_until)}</td>
          <td><StatusPill status={card.status} /></td>
          <td>{card.revoked_at ? <>{formatDate(card.revoked_at)}<small className="table-subtitle">{card.revocation_reason}</small></> : '—'}</td>
          {canIssue && <td>{card.status !== 'revoked' && <Button size="small" onClick={() => setDialog({ kind: 'revoke', number: card.number })}>Revoke card</Button>}</td>}
        </tr>)}</tbody>
      </table></div> : <Empty title="No ID cards issued" />}
      <Pagination offset={offset} hasMore={student.has_more} onChange={setOffset} />
    </section>
    {dialog?.kind === 'issue' && <FormDialog title="Issue student ID card" submitLabel="Confirm issue"
      close={() => { close(); setOffset(0); }} submit={(form) => write(path, 'POST', { valid_until: formText(form, 'valid_until') })}>
      <Field label="Valid through" name="valid_until" type="date" required slotProps={{ inputLabel: { shrink: true },
        htmlInput: { min: new Date().toISOString().slice(0, 10) } }} />
    </FormDialog>}
    {dialog?.kind === 'revoke' && <FormDialog title="Revoke student ID card" submitLabel="Confirm revocation" close={close}
      submit={(form) => write(`${path}/revoke${params({ number: dialog.number })}`, 'POST', { reason: formText(form, 'reason') })}>
      <Field label="Reason for revocation" name="reason" multiline required minRows={2} slotProps={{ htmlInput: { maxLength: 300 } }} />
    </FormDialog>}
  </>}</QueryView>;
}

export function VerifyStudentCard() {
  const [card, setCard] = useState<Card>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const write = useGroupWrite();

  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const number = formText(new FormData(event.currentTarget), 'number');
    setBusy(true);
    setCard(undefined);
    setError('');
    try {
      setCard(await write<Card>('/student-cards/verify', 'POST', { number }));
    } catch (failure) {
      setError(explain(failure));
    } finally {
      setBusy(false);
    }
  }

  return <>
    <PageHeading title="Verify student ID" />
    <form className="panel detail-panel" onSubmit={(event) => void verify(event)}>
      <Field label="Card number" name="number" required disabled={busy} slotProps={{ htmlInput: { maxLength: 25 } }}
        onChange={() => { setCard(undefined); setError(''); }} />
      <Button type="submit" variant="contained" loading={busy}>Verify card</Button>
      {error && <Alert severity="error">{error}</Alert>}
    </form>
    {card && <section className="panel detail-panel" aria-label="Verification result">
      <h2>{card.student_name}</h2>
      <div><StatusPill status={card.status} /></div>
      <dl className="record-details">
        <dt>Institution</dt><dd>{card.institution_name}</dd>
        <dt>Registration</dt><dd>{card.registration_number}</dd>
        <dt>Valid through</dt><dd>{formatDate(card.valid_until)}</dd>
      </dl>
    </section>}
  </>;
}

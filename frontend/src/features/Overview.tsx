import { Button } from '@mui/material';
import ApartmentOutlined from '@mui/icons-material/ApartmentOutlined';
import MapOutlined from '@mui/icons-material/MapOutlined';
import AccountTreeOutlined from '@mui/icons-material/AccountTreeOutlined';
import SchoolOutlined from '@mui/icons-material/SchoolOutlined';
import EastOutlined from '@mui/icons-material/EastOutlined';
import HistoryOutlined from '@mui/icons-material/HistoryOutlined';
import FactCheckOutlined from '@mui/icons-material/FactCheckOutlined';
import HowToRegOutlined from '@mui/icons-material/HowToRegOutlined';
import PeopleAltOutlined from '@mui/icons-material/PeopleAltOutlined';
import { Link } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useCan, useGroupQuery, useWorkspace } from '../app/workspace';
import { Empty, PageHeading, QueryView, StatusPill, formatDate } from '../components/ui';
import { auditLabel } from './auditLabels';
import type { AuditEntry, Overview as GroupOverview, RegistryPage } from '../services/types';

const metrics = [
  { kind: 'institution', label: 'Institutions', Icon: ApartmentOutlined, color: 'mint' },
  { kind: 'campus', label: 'Campuses', Icon: MapOutlined, color: 'blue' },
  { kind: 'department', label: 'Departments', Icon: AccountTreeOutlined, color: 'lilac' },
  { kind: 'program', label: 'Programs', Icon: SchoolOutlined, color: 'amber' },
] as const;
const operations = [
  { key: 'approvals', name: 'Pending approvals', section: '/approvals', Icon: FactCheckOutlined },
  { key: 'admissions', name: 'Admission applications', section: '/admissions', Icon: HowToRegOutlined },
  { key: 'students', name: 'Student records', section: '/students', Icon: PeopleAltOutlined },
] as const;



function InstitutionCard() {
  const institutions = useGroupQuery<RegistryPage>('/directory/institution?limit=5');
  return <section className="panel">
    <div className="panel-heading">
      <div><h2>Institutions</h2><p>Institutions in your current scope</p></div>
      <Button component={Link} to="/directory?kind=institution" endIcon={<EastOutlined />} size="small">View all</Button>
    </div>
    <QueryView query={institutions}>{({ items }) => items.length === 0 ? <Empty title="No institutions yet" /> :
      <div className="table-wrap"><table>
        <thead><tr><th>Institution</th><th>Location</th><th>Status</th></tr></thead>
        <tbody>{items.map((item) => <tr key={item.id}>
          <td><div className="table-name"><span className="entity-icon"><ApartmentOutlined fontSize="small" /></span>
            <span><strong>{item.name}</strong>{item.category && <small>{item.category}</small>}</span></div></td>
          <td>{item.city || '—'}</td><td><StatusPill status={item.active ? 'active' : 'suspended'} /></td>
        </tr>)}</tbody>
      </table></div>
    }</QueryView>
  </section>;
}

function ActivityCard({ entries }: { entries: AuditEntry[] }) {
  return <section className="panel">
    <div className="panel-heading">
      <div><h2>Recent activity</h2><p>Latest changes in this group</p></div>
      <Button component={Link} to="/audit" size="small" aria-label="View audit history" endIcon={<EastOutlined />} />
    </div>
    {!entries.length ? <Empty title="No recorded activity" icon={<HistoryOutlined />} /> :
      <ul className="activity-list">{entries.map((entry) => <li key={entry.sequence}>
        <span className="entity-icon"><HistoryOutlined fontSize="small" /></span>
        <div><strong>{auditLabel(entry)}</strong>
          <small>{typeof entry.data.name === 'string' ? entry.data.name : entry.role}</small></div>
        <time dateTime={entry.occurred_at}>{formatDate(entry.occurred_at, true)}</time>
      </li>)}</ul>}
  </section>;
}

export function Overview() {
  const { access } = useWorkspace();
  const overview = useGroupQuery<GroupOverview & { operations: Partial<Record<'approvals' | 'admissions' | 'students', number>> }>('/overview');
  const canAudit = useCan('audit.read') && access?.scope_kind === 'group';
  const canDirectory = useCan('directory.read');
  return <QueryView query={overview}>{(data) => {
    const visible = metrics.filter(({ kind }) => data.directory[kind]);
    const counts = visible.map(({ kind, label }) => ({
      name: label, Active: data.directory[kind]!.active, Suspended: data.directory[kind]!.total - data.directory[kind]!.active,
    }));
    return <>
      <PageHeading title="Overview" description="Your administration workspace at a glance." />
      <section className="overview-banner" aria-label="Current organization">
        <div className="banner-inner">
          <span className="banner-caption">{access?.role}</span>
          <h2>{access?.scope_kind === 'group' ? data.group.name : access?.scope_name}</h2>
          {canDirectory && <Button component={Link} to="/directory" variant="contained" size="small" endIcon={<EastOutlined />}>
            Open directory
          </Button>}
        </div>
      </section>
      {visible.length > 0 && <div className="metric-grid">
        {visible.map(({ kind, label, Icon, color }) => <Link className="panel metric-card" to={`/directory?kind=${kind}`} key={kind}>
          <span className={`metric-icon ${color}`}><Icon fontSize="small" /></span>
          <span className="metric-label">{label}</span>
          <strong>{data.directory[kind]!.total.toLocaleString('en-IN')}</strong>
          <small>{data.directory[kind]!.active.toLocaleString('en-IN')} active</small>
        </Link>)}
      </div>}
      <div className={`overview-grid ${!data.directory.institution || !canAudit ? 'single' : ''}`}>
        {data.directory.institution && <InstitutionCard />}
        {canAudit && <ActivityCard entries={data.activity} />}
      </div>
      {operations.some(({ key }) => data.operations[key] !== undefined) && <section className="panel">
        <div className="panel-heading"><div><h2>Operations</h2><p>Records in your current scope</p></div></div>
        <div className="operation-grid">{operations.filter(({ key }) => data.operations[key] !== undefined)
          .map(({ key, name, section, Icon }) => <Link key={key} to={section} className="operation">
            <span className="entity-icon"><Icon fontSize="small" /></span><span>{name}</span>
            <strong>{data.operations[key]!.toLocaleString('en-IN')}</strong><EastOutlined fontSize="small" />
          </Link>)}</div>
      </section>}
      {counts.length > 0 && <section className="panel chart-panel">
        <div className="panel-heading"><div><h2>Registry status</h2><p>Records under a suspended parent count as suspended.</p></div>
          <span className="chart-legend"><i /> Active <i /> Suspended</span></div>
        <div className="chart" aria-label={counts.map((entry) =>
          `${entry.name}: ${entry.Active} active, ${entry.Suspended} suspended`).join('; ')}>
          <ResponsiveContainer width="100%" height={220} minWidth={0}>
            <BarChart data={counts} layout="vertical" margin={{ right: 25, bottom: 0 }}>
              <CartesianGrid horizontal={false} stroke="var(--line)" strokeDasharray="4 4" />
              <XAxis type="number" allowDecimals={false} tick={{ fill: 'var(--muted)', fontSize: 12 }} />
              <YAxis type="category" dataKey="name" width={100} tick={{ fill: 'var(--muted)', fontSize: 12 }} />
              <Tooltip contentStyle={{ background: 'var(--surface)', color: 'var(--ink)', borderRadius: 10 }} />
              <Bar dataKey="Active" stackId="registry" isAnimationActive={false} fill="#36877a" maxBarSize={16} />
              <Bar dataKey="Suspended" stackId="registry" isAnimationActive={false} fill="#b78e56" maxBarSize={16} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>}
    </>;
  }}</QueryView>;
}

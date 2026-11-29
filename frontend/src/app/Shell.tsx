import { Suspense, useEffect, useState } from 'react';
import { CircularProgress, Drawer, IconButton, MenuItem, Select, Tooltip, Button, Alert } from '@mui/material';
import CalendarMonthOutlined from '@mui/icons-material/CalendarMonthOutlined';
import EventAvailableOutlined from '@mui/icons-material/EventAvailableOutlined';
import TimelineOutlined from '@mui/icons-material/TimelineOutlined';
import MenuBookOutlined from '@mui/icons-material/MenuBookOutlined';
import GridViewOutlined from '@mui/icons-material/GridViewOutlined';
import AccountTreeOutlined from '@mui/icons-material/AccountTreeOutlined';
import SupervisorAccountOutlined from '@mui/icons-material/SupervisorAccountOutlined';
import FactCheckOutlined from '@mui/icons-material/FactCheckOutlined';
import PeopleAltOutlined from '@mui/icons-material/PeopleAltOutlined';
import HowToRegOutlined from '@mui/icons-material/HowToRegOutlined';
import BadgeOutlined from '@mui/icons-material/BadgeOutlined';
import HistoryOutlined from '@mui/icons-material/HistoryOutlined';
import SearchOutlined from '@mui/icons-material/SearchOutlined';
import DarkModeOutlined from '@mui/icons-material/DarkModeOutlined';
import LightModeOutlined from '@mui/icons-material/LightModeOutlined';
import LogoutOutlined from '@mui/icons-material/LogoutOutlined';
import MenuOutlined from '@mui/icons-material/MenuOutlined';
import ChevronRight from '@mui/icons-material/ChevronRight';
import BusinessOutlined from '@mui/icons-material/BusinessOutlined';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useGroupQuery, useWorkspace } from './workspace';
import { Brand } from '../features/Login';
import { DirectorySearch } from '../features/DirectorySearch';
import { explain } from '../services/api';
import type { Overview } from '../services/types';

const groupLinks = [
  { path: '/', key: 'overview', Icon: GridViewOutlined, permission: '' },
  { path: '/directory', key: 'directory', Icon: AccountTreeOutlined, permission: 'directory.read' },
  { path: '/academics', key: 'academics', Icon: CalendarMonthOutlined, permission: 'directory.read' },
  { path: '/teaching', key: 'teaching', Icon: MenuBookOutlined, permission: 'academic.read' },
  { path: '/timetable', key: 'timetable', Icon: EventAvailableOutlined, permission: 'academic.read' },
  { path: '/progression', key: 'progression', Icon: TimelineOutlined, permission: 'progression.read' },
  { path: '/admissions', key: 'admissions', Icon: HowToRegOutlined, permission: 'admissions.read' },
  { path: '/students', key: 'students', Icon: PeopleAltOutlined, permission: 'student.read' },
  { path: '/student-cards/verify', key: 'verifyStudentId', Icon: BadgeOutlined, permission: 'student.card.verify' },
  { path: '/alumni', key: 'alumni', Icon: SupervisorAccountOutlined, permission: 'alumni.read' },
  { path: '/approvals', key: 'approvals', Icon: FactCheckOutlined, permission: 'approval.read' },
  { path: '/access', key: 'access', Icon: SupervisorAccountOutlined, permission: 'access.manage', groupOnly: true },
  { path: '/audit', key: 'audit', Icon: HistoryOutlined, permission: 'audit.read', groupOnly: true },
];
const platformLinks = [{ path: '/', key: 'platform', Icon: GridViewOutlined, permission: '' }];

export function Shell({ selectRole, dark, toggleTheme, signOut }: {
  selectRole: (grant: string) => void; dark: boolean; toggleTheme: () => void; signOut: () => Promise<void>;
}) {
  const { session, access } = useWorkspace();
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const overview = useGroupQuery<Overview>('/overview', !session.platform);
  const [mobile, setMobile] = useState(false);
  const [search, setSearch] = useState(false);
  const [error, setError] = useState('');
  const links = (session.platform ? platformLinks : groupLinks).filter((link) =>
    (!link.permission || access?.permissions.includes(link.permission)) &&
    (!('groupOnly' in link && link.groupOnly) || access?.scope_kind === 'group') &&
    (!['approvals', 'admissions', 'students', 'alumni', 'verifyStudentId'].includes(link.key) ||
      access?.scope_kind === 'group' || access?.scope_kind === 'institution'));
  const active = links.find((link) => link.path !== '/' && pathname.startsWith(link.path)) ?? links[0];
  const organization = session.platform ? 'Platform workspace' : overview.data?.group.name ?? access?.scope_name ?? 'Workspace';
  const canSearch = session.platform || access?.permissions.includes('directory.read');

  useEffect(() => {
    if (!canSearch) return;
    function keyboard(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setSearch(true);
      }
    }
    window.addEventListener('keydown', keyboard);
    return () => window.removeEventListener('keydown', keyboard);
  }, [canSearch]);

  const navigation = <>
    <Brand />
    <nav aria-label="Main navigation">
      <span className="nav-label">Workspace</span>
      {links.map(({ path, key, Icon }) => <NavLink key={key} end={path === '/'} to={path} onClick={() => setMobile(false)}>
        <Icon fontSize="small" /><span>{t(key)}</span>
      </NavLink>)}
    </nav>
    <div className="sidebar-footer">
      <div className="sidebar-user"><span className="user-initials">{session.username.slice(0, 2).toUpperCase()}</span>
        <span><strong>{session.username}</strong><small>{session.platform ? 'Platform administrator' : access?.role}</small></span>
      </div>
      <Tooltip title={t('signOut')}><IconButton aria-label={t('signOut')} onClick={() => void signOut().catch((reason) => setError(explain(reason)))}>
        <LogoutOutlined fontSize="small" />
      </IconButton></Tooltip>
    </div>
  </>;

  return <div className="workspace">
    <a href="#main-content" className="skip-link">Skip to main content</a>
    <aside className="sidebar">{navigation}</aside>
    <Drawer anchor="left" open={mobile} onClose={() => setMobile(false)} slotProps={{ paper: { className: 'sidebar sidebar-drawer' } }}>
      {navigation}
    </Drawer>
    <div className="workspace-main">
      <header className="topbar">
        <IconButton className="mobile-menu" aria-label="Open navigation" onClick={() => setMobile(true)}><MenuOutlined /></IconButton>
        <div className="breadcrumb">
          <BusinessOutlined fontSize="small" />
          <span title={organization}>{organization}</span>
          <ChevronRight className="breadcrumb-current" fontSize="small" />
          <strong className="breadcrumb-current">{t(active.key)}</strong>
        </div>
        <div className="topbar-actions">
          {canSearch && <Button color="inherit" className="global-search" startIcon={<SearchOutlined />}
            onClick={() => setSearch(true)} aria-label="Search the directory">
            <span>Search</span><kbd aria-hidden="true">Ctrl K</kbd>
          </Button>}
          {session.access.length > 1 && <Select size="small" value={access?.id ?? ''}
            inputProps={{ 'aria-label': 'Active role' }} className="role-picker" onChange={(event) => {
              selectRole(event.target.value);
              navigate('/');
            }}>
            {session.access.map((option) => <MenuItem key={option.id} value={option.id}>
              {option.role} · {option.scope_name}
            </MenuItem>)}
          </Select>}
          <Tooltip title={dark ? 'Light theme' : 'Dark theme'}>
            <IconButton aria-label={dark ? 'Use light theme' : 'Use dark theme'} onClick={toggleTheme}>
              {dark ? <LightModeOutlined fontSize="small" /> : <DarkModeOutlined fontSize="small" />}
            </IconButton>
          </Tooltip>
        </div>
      </header>
      <main id="main-content" tabIndex={-1} className="content">
        {error && <Alert severity="error" onClose={() => setError('')}>{error}</Alert>}
        <Suspense fallback={<CircularProgress size={26} aria-label="Loading page" />}><Outlet /></Suspense>
      </main>
    </div>
    {search && <DirectorySearch close={() => setSearch(false)} />}
  </div>;
}

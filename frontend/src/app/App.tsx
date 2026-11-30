import { lazy, useCallback, useEffect, useMemo, useState } from 'react';
import { Alert, Button, CircularProgress, ThemeProvider, createTheme } from '@mui/material';
import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from '@tanstack/react-query';
import { BrowserRouter, Link, Route, Routes, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { Login } from '../features/Login';
import { Empty } from '../components/ui';
import { ApiError, api, explain, setAccessToken } from '../services/api';
import { oidc } from '../services/oidc';
import type { AuthConfig, Session } from '../services/types';
import { WorkspaceContext, useWorkspace } from './workspace';
import { Shell } from './Shell';

const Overview = lazy(() => import('../features/Overview').then((file) => ({ default: file.Overview })));
const Teaching = lazy(() => import('../features/teaching/Teaching').then((file) => ({ default: file.Teaching })));
const AssessmentRecord = lazy(() => import('../features/assessments/AssessmentRecord').then((file) => ({ default: file.AssessmentRecord })));
const CourseResultRecord = lazy(() => import('../features/assessments/CourseResults').then((file) => ({ default: file.CourseResultRecord })));
const Timetable = lazy(() => import('../features/teaching/Timetable').then((file) => ({ default: file.Timetable })));
const AcademicCalendars = lazy(() => import('../features/AcademicCalendars').then((file) => ({ default: file.AcademicCalendars })));
const Progression = lazy(() => import('../features/progression/Progression').then((file) => ({ default: file.Progression })));
const RolloverRecord = lazy(() => import('../features/progression/RolloverRecord').then((file) => ({ default: file.RolloverRecord })));
const StudentPlacementHistory = lazy(() => import('../features/progression/RolloverRecord').then((file) => ({ default: file.StudentPlacementHistory })));
const StandingRecord = lazy(() => import('../features/standing/StandingRecord').then((file) => ({ default: file.StandingRecord })));
const StudentProfile = lazy(() => import('../features/students/StudentProfile').then((file) => ({ default: file.StudentProfile })));
const AcademicHistory = lazy(() => import('../features/students/AcademicHistory').then((file) => ({ default: file.AcademicHistory })));
const Graduation = lazy(() => import('../features/students/Graduation').then((file) => ({ default: file.Graduation })));
const AlumniDirectory = lazy(() => import('../features/students/Alumni').then((file) => ({ default: file.AlumniDirectory })));
const AlumniRecord = lazy(() => import('../features/students/Alumni').then((file) => ({ default: file.AlumniRecord })));
const StudentCards = lazy(() => import('../features/students/StudentCards').then((file) => ({ default: file.StudentCards })));
const VerifyStudentCard = lazy(() => import('../features/students/StudentCards').then((file) => ({ default: file.VerifyStudentCard })));
const SectionPlacement = lazy(() => import('../features/students/SectionPlacement').then((file) => ({ default: file.SectionPlacement })));
const Directory = lazy(() => import('../features/Directory').then((file) => ({ default: file.Directory })));
const Platform = lazy(() => import('../features/Platform').then((file) => ({ default: file.Platform })));
const AccessPage = lazy(() => import('../features/Access').then((file) => ({ default: file.AccessPage })));
const AuditPage = lazy(() => import('../features/Audit').then((file) => ({ default: file.AuditPage })));
const Approvals = lazy(() => import('../features/Approvals').then((file) => ({ default: file.Approvals })));
const ApprovalRecord = lazy(() => import('../features/Approvals').then((file) => ({ default: file.ApprovalRecord })));
const Admissions = lazy(() => import('../features/Admissions').then((file) => ({ default: file.Admissions })));
const ApplicationRecord = lazy(() => import('../features/Admissions').then((file) => ({ default: file.ApplicationRecord })));
const Students = lazy(() => import('../features/Admissions').then((file) => ({ default: file.Students })));

const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 20_000, retry: (failures, error) => !(error instanceof ApiError && error.status < 500) && failures < 1,
    },
  },
});

function StatusPage({ children }: { children: React.ReactNode }) {
  return <main className="status-page"><div className="panel detail-panel">{children}</div></main>;
}

function Permissions({ permission, groupOnly, institutionLevel, children }: {
  permission: string | string[]; groupOnly?: boolean; institutionLevel?: boolean; children: React.ReactNode;
}) {
  const { access } = useWorkspace();
  const permitted = (Array.isArray(permission) ? permission : [permission]).some((item) => access?.permissions.includes(item));
  const hasScope = (!groupOnly || access?.scope_kind === 'group') &&
    (!institutionLevel || access?.scope_kind === 'institution' || access?.scope_kind === 'group');
  if (!permitted || !hasScope) return <Alert severity="warning">Your active role cannot open this workspace.</Alert>;
  return children;
}

function StudentsRoute() {
  const [search] = useSearchParams();
  const q = search.get('q') ?? '';
  return <Students key={q} initialSearch={q} />;
}

function Sessions({ dark, toggleTheme }: { dark: boolean; toggleTheme: () => void }) {
  const cache = useQueryClient();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [selected, setSelected] = useState('');
  const [authError, setAuthError] = useState('');
  const [callbackComplete, setCallbackComplete] = useState(false);
  const config = useQuery({ queryKey: ['auth-config'], queryFn: () => api<AuthConfig>('/auth/config') });
  const oidcCallback = pathname === '/auth/callback' && config.data?.mode === 'oidc';
  const identity = useQuery({
    queryKey: ['session'], queryFn: () => api<Session>('/auth/session'),
    enabled: !!config.data && (!oidcCallback || callbackComplete),
  });
  const refresh = useCallback(async () => { await cache.invalidateQueries({ queryKey: ['session'] }); }, [cache]);
  const clearWorkspaces = useCallback(() => {
    cache.removeQueries({ queryKey: ['group'] });
    cache.removeQueries({ queryKey: ['platform'] });
    cache.removeQueries({ queryKey: ['directory-search'] });
  }, [cache]);
  useEffect(() => {
    if (!oidcCallback || !config.data || callbackComplete) return;
    const provider = config.data;
    void Promise.resolve().then(() => oidc(provider).signinRedirectCallback()).then(() => {
      setCallbackComplete(true);
      navigate('/', { replace: true });
    }).catch((reason) => setAuthError(explain(reason)));
  }, [oidcCallback, config.data, callbackComplete, navigate]);
  useEffect(() => {
    if (config.data?.mode !== 'oidc' || !config.data.issuer || !config.data.client_id) return;
    return oidc(config.data).events.addAccessTokenExpired(() => {
      clearWorkspaces();
      void refresh();
    });
  }, [clearWorkspaces, config.data, refresh]);

  if (authError) return <StatusPage><Alert severity="error">{authError}</Alert><Button component={Link} to="/" onClick={() => setAuthError('')}>Return to sign in</Button></StatusPage>;
  if (config.isError || (identity.isError && !(identity.error instanceof ApiError && identity.error.status === 401))) {
    return <StatusPage><Alert severity="error">{explain(config.error ?? identity.error)}</Alert>
      <Button onClick={() => void (config.isError ? config.refetch() : identity.refetch())}>Retry</Button></StatusPage>;
  }
  if (config.isPending || identity.isPending) return <StatusPage><CircularProgress size={28} aria-label="Loading workspace" /></StatusPage>;
  if (identity.isError || !identity.data) return <Login config={config.data} signedIn={refresh} />;
  const session = identity.data;
  const access = session.access.find((option) => option.id === selected) ?? session.access[0];
  async function signOut() {
    if (config.data?.mode === 'local') {
      await api('/auth/session', { method: 'DELETE' });
    } else if (config.data) {
      const manager = oidc(config.data);
      // Preserve the in-memory ID token until the provider's logout request has been prepared.
      try { await manager.signoutRedirect(); }
      catch (reason) { setAuthError(`Signed out locally. Provider sign-out failed. ${explain(reason)}`); }
      await manager.removeUser();
      setAccessToken();
    }
    setSelected('');
    clearWorkspaces();
    navigate('/', { replace: true });
    await refresh();
  }
  if (!session.platform && !access) return <StatusPage><Empty title="No active workspace"
    message="Ask your administrator to check your account’s role assignments and scope." />
    <Button onClick={() => void signOut().catch((reason) => setAuthError(explain(reason)))}>Sign out</Button></StatusPage>;
  return <WorkspaceContext.Provider value={{ config: config.data, session, access }}>
    <Routes key={`${session.user_id}:${access?.id ?? 'platform'}`}>
      <Route element={<Shell selectRole={setSelected} dark={dark} toggleTheme={toggleTheme} signOut={signOut} />}>
        <Route index element={session.platform ? <Platform /> : <Overview />} />
        <Route path="/directory" element={<Permissions permission="directory.read"><Directory /></Permissions>} />
        <Route path="/academics" element={<Permissions permission="directory.read"><Directory academic /></Permissions>} />
        <Route path="/academics/calendars" element={<Permissions permission="academic.read"><AcademicCalendars /></Permissions>} />
        <Route path="/teaching" element={<Permissions permission="academic.read"><Teaching /></Permissions>} />
        <Route path="/assessments/:assessmentId" element={<Permissions permission={['assessment.read', 'assessment.results']}><AssessmentRecord /></Permissions>} />
        <Route path="/course-results/:batchId" element={<Permissions permission={['assessment.read', 'assessment.results']}><CourseResultRecord /></Permissions>} />
        <Route path="/timetable" element={<Permissions permission="academic.read"><Timetable /></Permissions>} />
        <Route path="/progression" element={<Permissions permission="progression.read"><Progression /></Permissions>} />
        <Route path="/progression/rollovers/:rolloverId" element={<Permissions permission="progression.read"><RolloverRecord /></Permissions>} />
        <Route path="/progression/students/:studentId" element={<Permissions permission="progression.read" institutionLevel><StudentPlacementHistory /></Permissions>} />
        <Route path="/access" element={<Permissions permission="access.manage" groupOnly><AccessPage /></Permissions>} />
        <Route path="/audit" element={<Permissions permission="audit.read" groupOnly><AuditPage /></Permissions>} />
        <Route path="/approvals" element={<Permissions permission="approval.read" institutionLevel><Approvals /></Permissions>} />
        <Route path="/approvals/:requestId" element={<Permissions permission="approval.read" institutionLevel><ApprovalRecord /></Permissions>} />
        <Route path="/admissions" element={<Permissions permission="admissions.read" institutionLevel><Admissions /></Permissions>} />
        <Route path="/admissions/:applicationId" element={<Permissions permission="admissions.read" institutionLevel><ApplicationRecord /></Permissions>} />
        <Route path="/students" element={<Permissions permission="student.read" institutionLevel><StudentsRoute /></Permissions>} />
        <Route path="/students/:studentId/standing" element={<Permissions permission="student.standing.read" institutionLevel><StandingRecord /></Permissions>} />
        <Route path="/students/:studentId/profile" element={<Permissions permission="student.profile.read" institutionLevel><StudentProfile /></Permissions>} />
        <Route path="/students/:studentId/academic-history" element={<Permissions permission="student.history.read" institutionLevel><AcademicHistory /></Permissions>} />
        <Route path="/students/:studentId/graduation" element={<Permissions permission="graduation.read" institutionLevel><Graduation /></Permissions>} />
        <Route path="/students/:studentId/id-cards" element={<Permissions permission="student.card.read" institutionLevel><StudentCards /></Permissions>} />
        <Route path="/students/:studentId/placement" element={<Permissions permission="student.placement.read" institutionLevel><SectionPlacement /></Permissions>} />
        <Route path="/student-cards/verify" element={<Permissions permission="student.card.verify" institutionLevel><VerifyStudentCard /></Permissions>} />
        <Route path="/alumni" element={<Permissions permission="alumni.read" institutionLevel><AlumniDirectory /></Permissions>} />
        <Route path="/alumni/:studentId" element={<Permissions permission="alumni.read" institutionLevel><AlumniRecord /></Permissions>} />
        <Route path="*" element={<><Empty title="Page not found" /><Button component={Link} to="/">Return to overview</Button></>} />
      </Route>
    </Routes>
  </WorkspaceContext.Provider>;
}

export function App() {
  const [dark, setDark] = useState(() => localStorage.getItem('icms-theme') === 'dark');
  const theme = useMemo(() => createTheme({
    palette: {
      mode: dark ? 'dark' : 'light',
      primary: { main: dark ? '#7bd4be' : '#126756', contrastText: dark ? '#122b25' : '#ffffff' },
      background: { paper: dark ? '#19282c' : '#fff' },
    },
    typography: { fontFamily: '"DM Sans Variable", sans-serif', button: { textTransform: 'none', fontWeight: 700 } },
    shape: { borderRadius: 9 },
    components: {
      MuiButton: { defaultProps: { disableElevation: true } },
      MuiIconButton: { defaultProps: { size: 'small' } },
      MuiDialogActions: { styleOverrides: { root: { padding: '12px 24px 20px' } } },
    },
  }), [dark]);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    localStorage.setItem('icms-theme', dark ? 'dark' : 'light');
    return () => { delete document.documentElement.dataset.theme; };
  }, [dark]);
  return <ThemeProvider theme={theme}>
    <QueryClientProvider client={client}><BrowserRouter>
      <Sessions dark={dark} toggleTheme={() => setDark(!dark)} />
    </BrowserRouter></QueryClientProvider>
  </ThemeProvider>;
}

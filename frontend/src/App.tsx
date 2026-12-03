import {
  Button,
  Caption1,
  FluentProvider,
  Spinner,
  Tab,
  TabList,
  Title3,
  makeStyles,
  tokens,
  webDarkTheme,
  webLightTheme,
} from '@fluentui/react-components';
import { PersonRegular, ShieldKeyholeRegular, SignOutRegular } from '@fluentui/react-icons';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth';
import { EngineStatusBadge } from './components/EngineStatusBadge';
import { LanguageSwitcher } from './components/LanguageSwitcher';
import { StartupError } from './components/StartupError';
import { UpdateNotice } from './components/UpdateNotice';
import { AuditPage } from './pages/AuditPage';
import { BatchPage } from './pages/BatchPage';
import { Dashboard } from './pages/Dashboard';
import { DeanonymizePage } from './pages/DeanonymizePage';
import { DocumentsPage } from './pages/DocumentsPage';
import { LoginPage } from './pages/LoginPage';
import { HelpPage } from './pages/HelpPage';
import { ImagesPage } from './pages/ImagesPage';
import { Placeholder } from './pages/Placeholder';
import { ProfilesPage } from './pages/ProfilesPage';
import { RecognizersPage } from './pages/RecognizersPage';
import { SettingsPage } from './pages/SettingsPage';
import { TablesPage } from './pages/TablesPage';
import { TextPage } from './pages/TextPage';
import { ROUTES } from './routes';
import { UpdatesProvider } from './updates';

const IMPLEMENTED = new Set([
  '/',
  '/pomoc',
  '/tekst',
  '/profile',
  '/dokumenty',
  '/obrazy',
  '/wsadowo',
  '/tabele',
  '/deanonimizacja',
  '/rozpoznawacze',
  '/audyt',
  '/ustawienia',
]);

const useStyles = makeStyles({
  shell: {
    display: 'grid',
    gridTemplateRows: 'auto 1fr',
    gridTemplateColumns: '240px 1fr',
    height: '100vh',
    backgroundColor: tokens.colorNeutralBackground2,
  },
  header: {
    gridColumn: '1 / 3',
    display: 'flex',
    alignItems: 'center',
    gap: '12px',
    padding: '8px 16px',
    backgroundColor: tokens.colorNeutralBackground1,
    borderBottom: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  spacer: { flexGrow: 1 },
  nav: {
    padding: '8px',
    overflowY: 'auto',
    backgroundColor: tokens.colorNeutralBackground1,
    borderRight: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  main: { padding: '24px 32px', overflowY: 'auto', overflowX: 'hidden', minWidth: 0 },
});

function usePrefersDark(): boolean {
  const query = '(prefers-color-scheme: dark)';
  const [dark, setDark] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const mql = window.matchMedia(query);
    const onChange = (e: MediaQueryListEvent) => setDark(e.matches);
    mql.addEventListener('change', onChange);
    return () => mql.removeEventListener('change', onChange);
  }, []);
  return dark;
}

export function App() {
  const dark = usePrefersDark();
  return (
    <FluentProvider theme={dark ? webDarkTheme : webLightTheme}>
      <AuthProvider>
        <Shell />
      </AuthProvider>
    </FluentProvider>
  );
}

function Shell() {
  const styles = useStyles();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();
  const { me, can, logout, retry } = useAuth();

  if (me === null) return <Spinner style={{ marginTop: 80 }} label={t('login.checking')} />;
  if (me === 'offline') return <StartupError onRetry={retry} />;
  if (me.mode === 'server' && !me.authenticated) return <LoginPage />;
  const server = me.mode === 'server';
  const routes = ROUTES.filter((r) => r.path !== '/audyt' || can('admin'));

  return (
    <UpdatesProvider admin={can('admin')}>
      <div className={styles.shell}>
        <header className={styles.header}>
          <ShieldKeyholeRegular fontSize={24} aria-hidden />
          <Title3 as="span">{t('app.title')}</Title3>
          <div className={styles.spacer} />
          <EngineStatusBadge />
          {server && (
            <>
              <Caption1 title={me.login ?? ''}>
                <PersonRegular aria-hidden /> {me.display_name}
              </Caption1>
              <Button
                appearance="subtle"
                icon={<SignOutRegular />}
                onClick={() => {
                  void logout();
                  navigate('/');
                }}
              >
                {t('login.logout')}
              </Button>
            </>
          )}
          <LanguageSwitcher />
        </header>
        <nav className={styles.nav} aria-label={t('app.title')}>
          <TabList
            vertical
            selectedValue={location.pathname}
            onTabSelect={(_, data) => navigate(String(data.value))}
          >
            {routes.map((r) => (
              <Tab key={r.path} value={r.path} icon={r.icon}>
                {t(`nav.${r.key}`)}
              </Tab>
            ))}
          </TabList>
        </nav>
        <main className={styles.main}>
          <UpdateNotice />
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/tekst" element={<TextPage />} />
            <Route path="/profile" element={<ProfilesPage />} />
            <Route path="/dokumenty" element={<DocumentsPage />} />
            <Route path="/obrazy" element={<ImagesPage />} />
            <Route path="/wsadowo" element={<BatchPage />} />
            <Route path="/tabele" element={<TablesPage />} />
            <Route path="/deanonimizacja" element={<DeanonymizePage />} />
            <Route path="/rozpoznawacze" element={<RecognizersPage />} />
            <Route path="/pomoc" element={<HelpPage />} />
            <Route path="/ustawienia" element={<SettingsPage />} />
            {can('admin') && <Route path="/audyt" element={<AuditPage />} />}
            {ROUTES.filter((r) => !IMPLEMENTED.has(r.path)).map((r) => (
              <Route
                key={r.path}
                path={r.path}
                element={<Placeholder titleKey={`nav.${r.key}`} />}
              />
            ))}
          </Routes>
        </main>
      </div>
    </UpdatesProvider>
  );
}

import {
  FluentProvider,
  Tab,
  TabList,
  Title3,
  makeStyles,
  tokens,
  webDarkTheme,
  webLightTheme,
} from '@fluentui/react-components';
import { ShieldKeyholeRegular } from '@fluentui/react-icons';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { EngineStatusBadge } from './components/EngineStatusBadge';
import { LanguageSwitcher } from './components/LanguageSwitcher';
import { BatchPage } from './pages/BatchPage';
import { Dashboard } from './pages/Dashboard';
import { DeanonymizePage } from './pages/DeanonymizePage';
import { DocumentsPage } from './pages/DocumentsPage';
import { Placeholder } from './pages/Placeholder';
import { ProfilesPage } from './pages/ProfilesPage';
import { TablesPage } from './pages/TablesPage';
import { TextPage } from './pages/TextPage';
import { ROUTES } from './routes';

const IMPLEMENTED = new Set([
  '/',
  '/tekst',
  '/profile',
  '/dokumenty',
  '/wsadowo',
  '/tabele',
  '/deanonimizacja',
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
  const styles = useStyles();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();
  const dark = usePrefersDark();

  return (
    <FluentProvider theme={dark ? webDarkTheme : webLightTheme}>
      <div className={styles.shell}>
        <header className={styles.header}>
          <ShieldKeyholeRegular fontSize={24} aria-hidden />
          <Title3 as="span">{t('app.title')}</Title3>
          <div className={styles.spacer} />
          <EngineStatusBadge />
          <LanguageSwitcher />
        </header>
        <nav className={styles.nav} aria-label={t('app.title')}>
          <TabList
            vertical
            selectedValue={location.pathname}
            onTabSelect={(_, data) => navigate(String(data.value))}
          >
            {ROUTES.map((r) => (
              <Tab key={r.path} value={r.path} icon={r.icon}>
                {t(`nav.${r.key}`)}
              </Tab>
            ))}
          </TabList>
        </nav>
        <main className={styles.main}>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/tekst" element={<TextPage />} />
            <Route path="/profile" element={<ProfilesPage />} />
            <Route path="/dokumenty" element={<DocumentsPage />} />
            <Route path="/wsadowo" element={<BatchPage />} />
            <Route path="/tabele" element={<TablesPage />} />
            <Route path="/deanonimizacja" element={<DeanonymizePage />} />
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
    </FluentProvider>
  );
}

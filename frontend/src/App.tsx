import { useEffect, useRef, useState } from 'react';
import { Activity, BatteryCharging, Bell, HardDrive, History as HistoryIcon, ListTree, Settings as SettingsIcon } from 'lucide-react';
import { api, message, mutate, time } from './api';
import type { Theme } from './api';
import { Battery } from './Battery';
import { History } from './History';
import { useLive } from './live';
import { Overview } from './Overview';
import { Processes } from './Processes';
import { useResource } from './resources';
import { describeEvent, Rules } from './Rules';
import type { RuleEvent } from './Rules';
import { Settings } from './Settings';
import { Problem } from './shared';
import { Storage } from './Storage';

const pages = [
  { key: 'overview', label: 'Обзор', title: 'Обзор системы', icon: Activity },
  { key: 'processes', label: 'Процессы', title: 'Процессы', icon: ListTree },
  { key: 'history', label: 'История', title: 'История', icon: HistoryIcon },
  { key: 'battery', label: 'Батарея', title: 'Батарея', icon: BatteryCharging },
  { key: 'storage', label: 'Хранилище', title: 'Хранилище', icon: HardDrive },
  { key: 'rules', label: 'Правила', title: 'Правила', icon: Bell },
  { key: 'settings', label: 'Настройки', title: 'Настройки', icon: SettingsIcon },
] as const;

const currentPage = () => pages.find(page => `#${page.key}` === window.location.hash) ?? pages[0];

export default function App() {
  const [page, setPage] = useState(currentPage);
  const [theme, setTheme] = useState<Theme>(() => {
    const stored = localStorage.getItem('macpulse-theme');
    return stored === 'dark' || stored === 'light' ? stored : 'system';
  });
  const { snapshot, points, connected, stale } = useLive();
  const { data: events } = useResource<RuleEvent[]>('/api/events', 2000);
  const recent = events?.[0];
  const [dismissed, setDismissed] = useState<number>();
  const [settingsError, setSettingsError] = useState('');
  const themeRequest = useRef<Promise<void>>(Promise.resolve());

  useEffect(() => {
    const controller = new AbortController();
    api<{ theme: Theme }>('/api/settings', { signal: controller.signal })
      .then(settings => { if (!controller.signal.aborted) setTheme(settings.theme); })
      .catch(reason => { if (!controller.signal.aborted) setSettingsError(message(reason)); });
    return () => controller.abort();
  }, []);

  function changeTheme(value: Theme) {
    setTheme(value);
    setSettingsError('');
    themeRequest.current = themeRequest.current.then(async () => {
      try {
        await mutate('/api/settings', 'PUT', { theme: value });
        setSettingsError('');
      } catch (reason) {
        setSettingsError(message(reason));
      }
    });
  }

  useEffect(() => {
    function navigate() { setPage(currentPage()); }
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('macpulse-theme', theme);
  }, [theme]);

  const status = stale ? 'Данные устарели' : !snapshot ? 'Ожидание данных' : connected ? 'В потоке' : 'Резервный опрос';

  return <div className="shell">
    <a className="skip" href="#main-content" onClick={event => {
      event.preventDefault();
      document.getElementById('main-content')?.focus();
    }}>К содержимому</a>
    <aside className="sidebar">
      <a className="brand" href="#overview"><span className="brand-icon"><Activity size={25} strokeWidth={2.2} /></span><span>MacPulse</span></a>
      <nav aria-label="Разделы MacPulse">
        {pages.map(({ key, label, icon: Icon }) => <a key={key} href={`#${key}`} aria-current={page.key === key ? 'page' : undefined}>
          <Icon size={18} /><span>{label}</span>
        </a>)}
      </nav>
      <div className="sidebar-bottom">
        <span className={snapshot?.mode === 'demo' ? 'demo' : 'local'}>
          {snapshot?.mode === 'demo' ? 'Демо · учебные данные' : snapshot ? 'Локальный мониторинг' : 'Подключение…'}
        </span>
      </div>
    </aside>
    <main id="main-content" tabIndex={-1}>
      <header className="page-header">
        <h1>{page.title}</h1>
        <div className="connection">
          <span className={`status ${stale ? 'stale' : snapshot ? 'ready' : ''}`} role="status">{status}</span>
          {snapshot && <time dateTime={new Date(snapshot.captured_at * 1000).toISOString()}>{time(snapshot.captured_at)}</time>}
        </div>
      </header>
      {page.key === 'overview' && <Overview snapshot={snapshot} points={points} />}
      {page.key === 'processes' && <Processes snapshot={snapshot} stale={stale} />}
      {page.key === 'history' && <History />}
      {page.key === 'battery' && <Battery snapshot={snapshot} />}
      {recent && recent.id !== dismissed && Date.now() / 1000 - recent.captured_at < 45 && <div className="notice" role="status">
        <Bell size={17} /><span>Сработало правило. {describeEvent(recent)}</span>
        <a href="#rules">Журнал</a><button onClick={() => setDismissed(recent.id)}>Скрыть</button>
      </div>}
      {page.key === 'storage' && <Storage demo={snapshot?.mode === 'demo'} />}
      {page.key === 'rules' && <Rules events={events} />}
      {page.key === 'settings' && <>
        {settingsError && <Problem>{settingsError}</Problem>}
        <Settings theme={theme} setTheme={changeTheme} />
      </>}
    </main>
  </div>;
}

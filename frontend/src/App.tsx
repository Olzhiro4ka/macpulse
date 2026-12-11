import { useEffect, useState } from 'react';
import { Activity, BatteryCharging, Bell, HardDrive, History as HistoryIcon, ListTree, Settings as SettingsIcon } from 'lucide-react';
import { time } from './api';
import type { Theme } from './api';
import { Battery } from './Battery';
import { History } from './History';
import { useLive } from './live';
import { Overview } from './Overview';
import { Processes } from './Processes';
import { Empty } from './shared';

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
    <a className="skip" href="#main-content">К содержимому</a>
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
      {page.key === 'storage' && <Empty>Анализ папок появится после подключения сервиса сканирования.</Empty>}
      {page.key === 'rules' && <Empty>Журнал правил появится после подключения сервиса уведомлений.</Empty>}
      {page.key === 'settings' && <section className="panel padded">
        <h2>Оформление</h2><label>Тема <select value={theme} onChange={event => setTheme(event.target.value as Theme)}>
          <option value="system">Системная</option><option value="light">Светлая</option><option value="dark">Тёмная</option>
        </select></label>
      </section>}
    </main>
  </div>;
}
